function [res, met, net, rlc] = run_pipeline(dist, earth, net, rlc, mitigation, overrides, data)
%RUN_PIPELINE B(t) -> E(t) -> V_geo(t) -> GIC-loop dynamics -> metrics.
%   data (optional): struct with fields t, bx, by (imported record, 'mirror' padding).
if nargin < 5 || isempty(mitigation), mitigation = 'none'; end
if nargin < 6, overrides = []; end
if nargin >= 7 && ~isempty(data)
    t = data.t(:); bx = data.bx(:); by = data.by(:); pad = 'mirror';
else
    [t, bx, by] = geomagnetic_model(dist); pad = 'quiet';
end
[ex, ey] = geoelectric_model(t, bx, by, earth, pad);
[net, rlc] = apply_mitigation(mitigation, net, rlc, overrides);
[V, Idc, ~, Req] = gic_model(ex, ey, net);
sim = rlc_model(t, V, rlc, Req);
if strcmp(rlc.topology, 'series') && ~isempty(rlc.C_F)
    vdev = sim.v_C;                                         % blocking-device voltage
else
    vdev = sim.i * (net.R_ground_A_ohm + net.R_neutral_extra_ohm);  % neutral rise
end
res = table(t, bx, by, ex, ey, V, Idc, sim.i, vdev, 'VariableNames', ...
    {'t', 'Bx_nT', 'By_nT', 'Ex_V_km', 'Ey_V_km', 'V_geo_V', ...
     'I_gic_quasistatic_A', 'I_A', 'V_dev_V'});
t_end = [];
if ~isempty(dist), t_end = dist.onset_s + dist.duration_s; end
met = compute_metrics(t, sim.i, vdev, t_end);
end
