function verify_simulink()
%VERIFY_SIMULINK Acceptance checks for the Simulink models (analytic and vs rlc_model.m).
here = fileparts(mfilename('fullpath'));
addpath(fullfile(fileparts(here), 'matlab'));
nfail = 0;

base = struct('Lx_km', 3, 'Ly_km', 4, 'Req', 1, 'L', 5, 'i0', 0, 'v0', 0, ...
    'nonlinear', false, 'lam_sat', 50, 'L_sat', 0.5, 'rtol', 1e-8, 'atol', 1e-9);
E0 = 0.2;                       % Ex = Ey = 0.2 V/km -> V_geo = 0.2*3 + 0.2*4 = 1.4 V
Vc = E0 * 3 + E0 * 4;

% 1. line-voltage geometry + RL step response
t = (0:0.01:50)'; p = base; p.R = 2; p.C = [];
s = simulate_gic('series', t, E0 * ones(size(t)), E0 * ones(size(t)), p);
nfail = nfail + chk('V_geo = Ex*Lx + Ey*Ly', max(abs(s.V_geo - Vc)), 1e-9);
iex = (Vc / p.R) * (1 - exp(-p.R * t / p.L));
nfail = nfail + chk('RL step vs closed form', max(abs(s.i - iex)), 1e-5);

% 2. underdamped series RLC step vs closed form
p = base; p.R = 2; p.C = 2.6e-3; t = (0:0.005:30)';
s = simulate_gic('series', t, E0 * ones(size(t)), E0 * ones(size(t)), p);
al = p.R / (2 * p.L); wd = sqrt(1 / (p.L * p.C) - al^2);
iex = Vc / (p.L * wd) * exp(-al * t) .* sin(wd * t);
nfail = nfail + chk('RLC step vs closed form (rel. to peak)', max(abs(s.i - iex)) / max(abs(iex)), 1e-5);

% 3. energy balance: int V i dt = int R i^2 dt + L i^2/2 + C vC^2/2
Win = trapz(t, Vc * s.i);
Wst = p.R * trapz(t, s.i.^2) + 0.5 * p.L * s.i(end)^2 + 0.5 * p.C * s.v_C(end)^2;
nfail = nfail + chk('energy balance (relative)', abs(Win - Wst) / abs(Win), 1e-3);

% 4. DC blocking with series C
t = (0:0.02:100)'; s = simulate_gic('series', t, E0 * ones(size(t)), E0 * ones(size(t)), p);
nfail = nfail + chk('DC blocked: |i(end)|', abs(s.i(end)), 1e-6);
nfail = nfail + chk('DC blocked: vC(end) -> V_geo', abs(s.v_C(end) - Vc), 1e-6);

% 5/6. against matlab/rlc_model.m for a smooth pulse
t = (0:1:400)'; e = 20 * exp(-((t - 150) / 40).^2);
P = default_params(); Vp = e * (base.Lx_km + base.Ly_km);      % ex = ey = e
cfg = P.rlc; cfg.R_ohm = 2; cfg.C_F = []; cfg.nonlinear = true; cfg.lambda_sat_Wb = 5; cfg.L_sat_H = 0.5;
ref = rlc_model(t, Vp, cfg, 2);
p = base; p.R = 2; p.C = []; p.nonlinear = true; p.lam_sat = 5; p.L_sat = 0.5;
s = simulate_gic('series', t, e, e, p);
nfail = nfail + chk('nonlinear series vs rlc_model (rel.)', max(abs(s.i - ref.i)) / max(abs(ref.i)), 1e-3);

cfg = P.rlc; cfg.topology = 'parallel';
ref = rlc_model(t, Vp, cfg, 2);
p = base; p.Rs = cfg.R_source_ohm; p.RL = cfg.R_L_ohm; p.Rp = cfg.R_shunt_ohm; p.Cs = cfg.C_shunt_F;
s = simulate_gic('parallel', t, e, e, p);
nfail = nfail + chk('parallel i_source vs rlc_model (rel.)', max(abs(s.i - ref.i)) / max(abs(ref.i)), 1e-3);

% 7. network bookkeeping, quasi-static limit, sign symmetry, zero input
t = (0:0.01:100)'; z = ones(size(t));
p = base; p.R = 2; p.C = [];
s = simulate_gic('series', t, E0 * z, E0 * z, p);
nfail = nfail + chk('I_qs = V_geo / Req', max(abs(s.I_qs - s.V_geo / p.Req)), 1e-9);
nfail = nfail + chk('quasi-static limit i(end) = V/R', abs(s.i(end) - Vc / p.R), 1e-6);
sn = simulate_gic('series', t, -E0 * z, -E0 * z, p);
nfail = nfail + chk('sign symmetry (V -> -V gives i -> -i)', max(abs(sn.i + s.i)), 1e-9);
s0 = simulate_gic('series', t, 0 * z, 0 * z, p);
nfail = nfail + chk('zero input gives zero response', max(abs(s0.i)), 1e-12);

% 8. initial conditions
t = (0:0.01:20)'; z = zeros(size(t));
pI = base; pI.R = 2; pI.C = []; pI.i0 = 3;
s = simulate_gic('series', t, z, z, pI);
nfail = nfail + chk('i0 free decay vs closed form', max(abs(s.i - 3 * exp(-pI.R * t / pI.L))), 1e-5);
pV = base; pV.R = 2; pV.C = 2.6e-3; pV.v0 = 5; t = (0:0.005:100)'; z = zeros(size(t));
s = simulate_gic('series', t, z, z, pV);
nfail = nfail + chk('v0: i(0) = 0', abs(s.i(1)), 1e-12);
W0 = 0.5 * pV.C * pV.v0^2;
Wd = pV.R * trapz(t, s.i.^2) + 0.5 * pV.L * s.i(end)^2 + 0.5 * pV.C * s.v_C(end)^2;
nfail = nfail + chk('v0: stored energy fully dissipated (rel.)', abs(Wd - W0) / W0, 1e-3);

% 9. time-step convergence (resampling grid 0.005 s vs 0.02 s)
pC = base; pC.R = 2; pC.C = 2.6e-3;
tA = (0:0.005:30)'; tB = (0:0.02:30)';
sA = simulate_gic('series', tA, E0 * ones(size(tA)), E0 * ones(size(tA)), pC);
sB = simulate_gic('series', tB, E0 * ones(size(tB)), E0 * ones(size(tB)), pC);
nfail = nfail + chk('time-step convergence (rel. to peak)', ...
    max(abs(sA.i(1:4:end) - sB.i)) / max(abs(sA.i)), 1e-3);

% 10. nonlinear curve reduces to linear when lam_sat is never reached
t = (0:1:400)'; e = 20 * exp(-((t - 150) / 40).^2);
pL = base; pL.R = 2; pL.C = [];
pN = pL; pN.nonlinear = true; pN.lam_sat = 1e6; pN.L_sat = 0.5;
sL = simulate_gic('series', t, e, e, pL); sN = simulate_gic('series', t, e, e, pN);
nfail = nfail + chk('nonlinear -> linear limit', max(abs(sL.i - sN.i)) / max(abs(sL.i)), 1e-5);

% 11. parallel topology: DC divider and KCL at steady state
pp = base; pp.Rs = 1.5; pp.RL = 0.5; pp.Rp = 1e6; pp.Cs = 1e-3;
t = (0:0.05:300)'; z = ones(size(t));
sp = simulate_gic('parallel', t, E0 * z, E0 * z, pp);
Rpar = 1 / (1 / pp.RL + 1 / pp.Rp); vexp = Vc * Rpar / (pp.Rs + Rpar);
nfail = nfail + chk('parallel DC divider v(end)', abs(sp.v_node(end) - vexp), 1e-6);
nfail = nfail + chk('parallel KCL at DC (shunt C carries no DC)', ...
    abs(sp.i(end) - sp.i_L(end) - sp.v_node(end) / pp.Rp), 1e-6);

% 12. parameter validation
try
    simulate_gic('delta', t, z, z, pp); ok = false;
catch ME
    ok = strcmp(ME.identifier, 'gic:param');
end
nfail = nfail + chk('invalid topology raises gic:param', double(~ok), 0);

if nfail == 0, fprintf('\nAll Simulink checks passed.\n');
else, fprintf('\n%d check(s) FAILED.\n', nfail); end
end

function bad = chk(name, err, tol)
bad = ~(err <= tol);
fprintf('%-6s %-44s err = %.3e (tol %.0e)\n', ternary(bad, 'FAIL', 'PASS'), name, err, tol);
end

function y = ternary(c, a, b)
if c, y = a; else, y = b; end
end
