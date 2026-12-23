function run_simulink_scenarios(srcDir, outDir)
%RUN_SIMULINK_SCENARIOS Re-run every MATLAB result case through the Simulink model.
%   For each results/matlab/<case>.csv + <case>_meta.json this reads the geoelectric
%   field E(t) and the (already mitigated) network and RLC configuration, runs the
%   Simulink GIC network + RLC loop, and writes results/simulink/<case>.csv and
%   <case>_meta.json in the same format as the MATLAB export, so
%       python -m validation.compare_environments --test results/simulink --label Simulink
%   works unchanged.
%   Identical inputs by construction: E(t), geometry, R, L, C, initial conditions.
here = fileparts(mfilename('fullpath'));
root = fileparts(here);
addpath(fullfile(root, 'matlab'));                 % compute_metrics
if nargin < 1, srcDir = fullfile(root, 'results', 'matlab'); end
if nargin < 2, outDir = fullfile(root, 'results', 'simulink'); end
if ~isfolder(outDir), mkdir(outDir); end

files = dir(fullfile(srcDir, '*_meta.json'));
if isempty(files), error('gic:param', 'no *_meta.json found in %s', srcDir); end
fprintf('%-38s %10s %10s %10s %9s\n', 'case', 'dI/Ipk', 'dVdev/Vpk', 'dV_geo/Vpk', 'time[s]');

for f = 1:numel(files)
    base = erase(files(f).name, '_meta.json');
    meta = jsondecode(fileread(fullfile(files(f).folder, files(f).name)));
    T = readtable(fullfile(srcDir, [base '.csv']));
    cfg = meta.configs; net = cfg.network; rlc = cfg.rlc;

    seg = reshape(net.segments, [], 2);            % [length_km, azimuth_deg]
    p = struct('Lx_km', sum(seg(:, 1) .* cosd(seg(:, 2))), ...
               'Ly_km', sum(seg(:, 1) .* sind(seg(:, 2))), ...
               'Req', cfg.R_eq_ohm, 'L', rlc.L_H, 'i0', rlc.i0_A, 'v0', rlc.v0_V, ...
               'nonlinear', logical(rlc.nonlinear), 'lam_sat', rlc.lambda_sat_Wb, ...
               'L_sat', rlc.L_sat_H, 'rtol', rlc.rtol, 'atol', rlc.atol);
    topo = rlc.topology;
    if strcmp(topo, 'series')
        p.R = rlc.R_ohm; if isempty(p.R), p.R = cfg.R_eq_ohm; end
        p.C = rlc.C_F;
    else
        p.Rs = rlc.R_source_ohm; p.RL = rlc.R_L_ohm; p.Rp = rlc.R_shunt_ohm; p.Cs = rlc.C_shunt_F;
    end

    tic;
    s = simulate_gic(topo, T.t, T.Ex_V_km, T.Ey_V_km, p);
    el = toc;

    if strcmp(topo, 'series') && ~isempty(p.C)
        vdev = s.v_C;
    else
        vdev = s.i * (net.R_ground_A_ohm + net.R_neutral_extra_ohm);
    end
    res = table(T.t, T.Bx_nT, T.By_nT, T.Ex_V_km, T.Ey_V_km, s.V_geo, s.I_qs, s.i, vdev, ...
        'VariableNames', {'t', 'Bx_nT', 'By_nT', 'Ex_V_km', 'Ey_V_km', 'V_geo_V', ...
                          'I_gic_quasistatic_A', 'I_A', 'V_dev_V'});
    writetable(res, fullfile(outDir, [base '.csv']));

    d = cfg.disturbance;
    met = compute_metrics(T.t, s.i, vdev, d.onset_s + d.duration_s);
    if istable(met), met = table2struct(met); end
    m = meta;
    m.environment = sprintf('Simulink (MATLAB %s)', version);
    m.created_utc = char(datetime('now', 'TimeZone', 'UTC', 'Format', 'yyyy-MM-dd''T''HH:mm:ss''Z'''));
    m.metrics = met;
    fid = fopen(fullfile(outDir, [base '_meta.json']), 'w');
    fwrite(fid, jsonencode(m, 'PrettyPrint', true)); fclose(fid);

    nI = norm_diff(s.i, T.I_A); nV = norm_diff(vdev, T.V_dev_V); nG = norm_diff(s.V_geo, T.V_geo_V);
    fprintf('%-38s %10.2e %10.2e %10.2e %9.1f\n', base, nI, nV, nG, el);
end
fprintf('Done. Results in %s\n', outDir);
end

function d = norm_diff(a, b)
den = max(abs(b));
if den == 0, den = 1; end
d = max(abs(a(:) - b(:))) / den;
end
