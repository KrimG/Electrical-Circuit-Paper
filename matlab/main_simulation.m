%MAIN_SIMULATION Stage 2 scenario matrix: 10 min / 1 h / 6 h main phase x mitigations.
%   Hypothetical cases. Writes results/matlab/<scenario>_<mitigation>.csv + _meta.json,
%   summary.csv, and chain_1h.png/.pdf. Compare with the Python reference using:
%   python -m validation.compare_environments --test results/matlab --label MATLAB
here = fileparts(mfilename('fullpath'));
addpath(here);
outdir = fullfile(here, '..', 'results', 'matlab');
if ~exist(outdir, 'dir'), mkdir(outdir); end

P = default_params();
scen = {'10min', 600; '1h', 3600; '6h', 21600};
mits = fieldnames(mitigation_catalog())';
store = containers.Map();
rows = {};
tic
for s = 1:size(scen, 1)
    dist = P.dist; dist.duration_s = scen{s, 2}; dist.amplitude_nT = -500;
    for m = mits
        [res, met, n2, r2] = run_pipeline(dist, P.earth, P.net, P.rlc, m{1});
        key = [scen{s, 1} '_' m{1}];
        store(key) = res;
        cfg = struct('disturbance', dist, 'earth', P.earth, 'network', n2, ...
                     'R_eq_ohm', gic_Req(n2), 'rlc', r2, 'mitigation', m{1});
        export_results(fullfile(outdir, key), res, met, cfg);
        rows(end+1, :) = {scen{s, 1}, m{1}, met.peak_current_A, met.rms_current_A, ...
            met.peak_voltage_deviation_V, met.settling_time_after_disturbance_s}; %#ok<SAGROW>
        fprintf('%-6s %-30s peak I = %9.4f A\n', scen{s, 1}, m{1}, met.peak_current_A);
    end
end
fprintf('Elapsed %.1f s\n', toc);

S = cell2table(rows, 'VariableNames', {'scenario', 'mitigation', 'peak_current_A', ...
    'rms_current_A', 'peak_voltage_deviation_V', 'settling_time_after_disturbance_s'});
eff = zeros(height(S), 1);
for k = 1:height(S)
    base = S.peak_current_A(strcmp(S.scenario, S.scenario{k}) & strcmp(S.mitigation, 'none'));
    eff(k) = 100 * (1 - S.peak_current_A(k) / base);
end
S.mitigation_effectiveness_pct = eff;
writetable(S, fullfile(outdir, 'summary.csv'));
disp(S);

% Publication figure: full chain, 1 h case
r0 = store('1h_none'); th = r0.t / 3600;
fig = figure('Color', 'w', 'Position', [100 100 800 900]);
tl = tiledlayout(fig, 4, 1, 'TileSpacing', 'compact');
nexttile; plot(th, r0.Bx_nT - r0.Bx_nT(1), 'LineWidth', 1.2); ylabel('\DeltaB_x (nT)'); grid on
nexttile; plot(th, r0.Ey_V_km, th, r0.Ex_V_km, 'LineWidth', 1.2);
ylabel('E (V/km)'); legend('E_y', 'E_x'); grid on
nexttile; hold on
plot(th, r0.I_gic_quasistatic_A, 'k--', 'DisplayName', 'quasi-static V/R_{eq}');
for m = mits
    r = store(['1h_' m{1}]);
    plot(th, r.I_A, 'LineWidth', 1.1, 'DisplayName', strrep(m{1}, '_', ' '));
end
ylabel('Neutral GIC (A)'); legend('Location', 'northeast', 'FontSize', 7); grid on
nexttile; rc = store('1h_neutral_blocking_capacitor');
plot(th, rc.V_dev_V, th, r0.V_dev_V, 'LineWidth', 1.2);
ylabel('V (V)'); xlabel('Time (h)'); grid on
legend('blocking-cap voltage', 'neutral voltage rise (unmitigated)', 'FontSize', 7);
title(tl, 'MATLAB – hypothetical 1 h, 500 nT disturbance');
exportgraphics(fig, fullfile(outdir, 'chain_1h.png'), 'Resolution', 200);
exportgraphics(fig, fullfile(outdir, 'chain_1h.pdf'), 'ContentType', 'vector');
fprintf('Results written to %s\n', outdir);
