function r = simulate_gic(topology, t, ex, ey, p)
%SIMULATE_GIC Run gic_series / gic_parallel for one case and return sampled results on t.
%   topology : 'series' | 'parallel'
%   t, ex, ey: time [s] and geoelectric field components [V/km] (column vectors)
%   p fields (all scalars unless noted):
%     Lx_km, Ly_km   projected line length: Lx = sum(L cos az), Ly = sum(L sin az)
%     Req            network equivalent resistance [ohm] (for I_qs = V_geo/Req)
%     L, i0, v0, nonlinear, lam_sat, L_sat, rtol, atol
%     series  : R (loop resistance), C ([] if no capacitor)
%     parallel: Rs, RL, Rp, Cs
%   Returns struct with t, V_geo, I_qs and
%     series : i, v_C            parallel: i (= i_source), i_L, v_node
if ~any(strcmp(topology, {'series', 'parallel'}))
    error('gic:param', 'topology must be series or parallel');
end
here = fileparts(mfilename('fullpath'));
mdl = ['gic_' topology];
if ~bdIsLoaded(mdl)
    f = fullfile(here, [mdl '.slx']);
    if ~isfile(f), model_creation(); end
    load_system(f);
end
t = t(:); ex = ex(:); ey = ey(:);
dt = min(diff(t));

if p.nonlinear, lamS = p.lam_sat; Ls = p.L_sat; else, lamS = 1e30; Ls = p.L; end
v = struct();
v.ex_ts = timeseries(ex, t);  v.ey_ts = timeseries(ey, t);
v.tgrid = t.';       % solver output times (dense-output interpolation, not linear resampling)
v.Lx_km = p.Lx_km;  v.Ly_km = p.Ly_km;  v.invReq = 1 / p.Req;
v.lam_sat = lamS;   v.invLsat = 1 / Ls;  v.dInv = 1 / p.L - 1 / Ls;
v.lam0 = current_to_flux(p.i0, p);
switch topology
    case 'series'
        hasC = ~isempty(p.C);
        v.R_loop = p.R;
        if hasC, v.invC = 1 / p.C; else, v.invC = 0; end
        v.vC0 = hasC * p.v0;
        solver = 'ode45';
    case 'parallel'
        v.invRs = 1 / p.Rs; v.invRp = 1 / p.Rp; v.invCs = 1 / p.Cs;
        v.R_L = p.RL; v.v0 = p.v0;
        solver = 'ode15s';
    otherwise
        error('gic:param', 'topology must be series or parallel');
end

si = Simulink.SimulationInput(mdl);
fn = fieldnames(v);
for k = 1:numel(fn), si = setVariable(si, fn{k}, v.(fn{k})); end
si = setModelParameter(si, 'Solver', solver, ...
    'StartTime', num2str(t(1), '%.15g'), 'StopTime', num2str(t(end), '%.15g'), ...
    'MaxStep', num2str(dt, '%.15g'), 'RelTol', num2str(p.rtol, '%.3g'), ...
    'AbsTol', num2str(p.atol, '%.3g'), ...
    'OutputOption', 'SpecifiedOutputTimes', 'OutputTimes', 'tgrid');
out = sim(si);
if ~isempty(out.ErrorMessage)
    error('gic:solver', 'Simulink run failed: %s', out.ErrorMessage);
end

grab = @(name) resample_log(out.(name), t);
r = struct('t', t, 'V_geo', grab('log_V'), 'I_qs', grab('log_Iqs'), 'solver', solver);
if strcmp(topology, 'series')
    r.i = grab('log_i'); r.v_C = grab('log_vC');
else
    r.i_L = grab('log_iL'); r.v_node = grab('log_v'); r.i = grab('log_is');
end
end

function y = resample_log(ts, t)
[tu, iu] = unique(ts.Time(:), 'last');          % variable-step logs can repeat a time
d = ts.Data(:); d = d(iu);
y = interp1(tu, d, t, 'linear', 'extrap');
end

function lam = current_to_flux(i, p)
if ~p.nonlinear, lam = p.L * i; return, end
isat = p.lam_sat / p.L; a = abs(i);
if a <= isat
    lam = sign(i) * p.L * a;
else
    lam = sign(i) * (p.lam_sat + (a - isat) * p.L_sat);
end
end
