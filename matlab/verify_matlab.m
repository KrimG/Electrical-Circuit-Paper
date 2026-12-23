function results = verify_matlab()
%VERIFY_MATLAB Stage 2 verification: the same 23 analytic/limit-case checks as
%   validation/verify_stage1.py. Run from the matlab/ folder:  verify_matlab
mu0 = 4e-7 * pi;
P = default_params();
R = {};

% 1-2. Half-space impedance magnitude and phase
rho = 100; f = [1e-4; 1e-3; 1e-2]; w = 2*pi*f;
hs = struct('resistivity_ohm_m', rho, 'thickness_m', NaN);
Z = surface_impedance(f, hs);
R(end+1,:) = chk('Half-space |Z| analytic', max(abs(abs(Z) ./ sqrt(w*mu0*rho) - 1)), 1e-12);
R(end+1,:) = chk('Half-space phase = +45 deg', max(abs(rad2deg(angle(Z)) - 45)), 1e-9);

% 3. Identical layers collapse to a half-space
same = struct('resistivity_ohm_m', {rho, rho, rho}, 'thickness_m', {5e3, 30e3, NaN});
R(end+1,:) = chk('Identical layers == half-space', max(abs(surface_impedance(f, same) ./ Z - 1)), 1e-12);

% 4. Skin-depth limit
two = struct('resistivity_ohm_m', {10, 1000}, 'thickness_m', {50e3, NaN});
top = struct('resistivity_ohm_m', 10, 'thickness_m', NaN);
R(end+1,:) = chk('Skin-depth limit (top layer dominates at 1 Hz)', ...
    abs(surface_impedance(1, two) / surface_impedance(1, top) - 1), 1e-9);

% 5-6. FFT plane-wave E vs analytic sinusoid (mirror padding)
dt = 1; T = 600; B0 = 100;
t = (0:dt:20*T - dt)';
by = B0 * sin(2*pi*t/T);
[ex, ey] = geoelectric_model(t, zeros(size(t)), by, hs, 'mirror');
wv = 2*pi/T;
ex_true = B0*1e-9/mu0 * sqrt(wv*mu0*rho) * sin(wv*t + pi/4) * 1e3;
n = numel(t); mid = floor(n/4)+1:floor(3*n/4);
R(end+1,:) = chk('FFT plane-wave E vs analytic (central half)', ...
    max(abs(ex(mid) - ex_true(mid))) / max(abs(ex_true)), 2e-2);
R(end+1,:) = chk('Ey = 0 when Bx is constant', max(abs(ey)), 1e-12);

% 7. Quiet padding vs long genuine quiet lead-in
dq = P.dist;
[tq, bxq, byq] = geomagnetic_model(dq);
[~, eyq] = geoelectric_model(tq, bxq, byq, P.earth);
dl = dq; dl.onset_s = dq.onset_s + 21600; dl.t_end_s = disturbance_end_time(dq) + 21600;
[tl, bxl, byl] = geomagnetic_model(dl);
[~, eyl] = geoelectric_model(tl, bxl, byl, P.earth);
R(end+1,:) = chk('Quiet padding vs long real lead-in (max diff / peak)', ...
    max(abs(eyq - eyl(21601:21600+numel(eyq)))) / max(abs(eyq)), 5e-3);

% 8-10. Line voltage geometry
net = P.net; net.segments = [150 0];
R(end+1,:) = chk('Parallel uniform field: V = E L', abs(gic_model(2, 0, net) - 300), 1e-9);
net.segments = [150 90];
R(end+1,:) = chk('Perpendicular field: V = 0', abs(gic_model(2, 0, net)), 1e-9);
net.segments = [100 0; 100 90; 100 180];
R(end+1,:) = chk('Closed-ish path: only net displacement counts', abs(gic_model(1, 1, net) - 100), 1e-9);

% 11. Req bookkeeping
R(end+1,:) = chk('R_eq = R_line/3 + R_w/3 + R_g', abs(gic_Req(P.net) - (0.02*200/3 + 1/3 + 0.4)), 1e-12);

% 12-13. Series RL step
V0 = 200; t = (0:0.01:30)';
c = P.rlc; c.R_ohm = 2; c.L_H = 5;
s = rlc_model(t, V0*ones(size(t)), c);
ia = V0/2 * (1 - exp(-2*t/5));
R(end+1,:) = chk('Series RL step vs analytic', max(abs(s.i - ia)) / (V0/2), 1e-6);
R(end+1,:) = chk('RL steady state = V/R_eq (quasi-DC GIC)', abs(s.i(end) - V0/2) / (V0/2), 1e-4);

% 14-16. Series RLC step (underdamped), DC blocking
Rr = 2; L = 5; C = 2.5e-3;
c = P.rlc; c.R_ohm = Rr; c.L_H = L; c.C_F = C;
t = (0:1e-3:40)';
s = rlc_model(t, V0*ones(size(t)), c);
a = Rr/(2*L); wd = sqrt(1/(L*C) - a^2);
ia = V0/(L*wd) * exp(-a*t) .* sin(wd*t);
R(end+1,:) = chk('Series RLC step vs analytic', max(abs(s.i - ia)) / max(abs(ia)), 1e-5);
R(end+1,:) = chk('Capacitor blocks DC: final i ~ 0', abs(s.i(end)) / max(abs(ia)), 1e-3);
R(end+1,:) = chk('Capacitor charges to V_geo', abs(s.v_C(end) - V0) / V0, 1e-3);

% 17. Energy balance
Ein = trapz(t, V0 * s.i); ER = trapz(t, Rr * s.i.^2);
Est = 0.5*L*s.i(end)^2 + 0.5*C*s.v_C(end)^2;
R(end+1,:) = chk('Energy balance (series RLC)', abs(Ein - ER - Est) / Ein, 1e-4);

% 18-19. Parallel topology DC steady state
c = P.rlc; c.topology = 'parallel'; c.R_source_ohm = 1.5; c.R_L_ohm = 0.5;
c.R_shunt_ohm = 10; c.C_shunt_F = 1e-2; c.L_H = 1;
t = (0:0.01:60)';
s = rlc_model(t, V0*ones(size(t)), c);
Rpar = 1/(1/0.5 + 1/10); vss = V0 * Rpar / (1.5 + Rpar);
R(end+1,:) = chk('Parallel: DC node voltage divider', abs(s.v_node(end) - vss) / vss, 1e-4);
R(end+1,:) = chk('Parallel: KCL i_s = i_L + v/R_p (C current -> 0)', ...
    abs(s.i_source(end) - s.i_L(end) - s.v_node(end)/10) / s.i_source(end), 1e-4);

% 20-21. Nonlinear magnetization
t = (0:0.01:30)'; Vs = V0*ones(size(t));
c = P.rlc; c.R_ohm = 2; c.L_H = 5;
lin = rlc_model(t, Vs, c);
c.nonlinear = true; c.lambda_sat_Wb = 1e6; c.L_sat_H = 0.5;
nl = rlc_model(t, Vs, c);
R(end+1,:) = chk('Nonlinear == linear below saturation', max(abs(nl.i - lin.i)) / 100, 1e-6);
c.lambda_sat_Wb = 50;
nls = rlc_model(t, Vs, c);
R(end+1,:) = chk('Saturation speeds rise, same DC final value', ...
    abs(nls.i(end) - 100)/100 + double(nls.i(201) <= lin.i(201)), 1e-4);

% 22. Time-step convergence of the full chain
pk = zeros(1, 3); dts = [2 1 0.5];
for k = 1:3
    d = P.dist; d.dt_s = dts(k); d.duration_s = 1800; d.t_end_s = 6000;
    [tt, bx, by] = geomagnetic_model(d);
    [exx, eyy] = geoelectric_model(tt, bx, by, P.earth);
    [vv, ~, ~, Req] = gic_model(exx, eyy, P.net);
    s = rlc_model(tt, vv, P.rlc, Req);
    pk(k) = max(abs(s.i));
end
R(end+1,:) = chk('Time-step convergence: peak GIC (dt=1 vs 0.5 s)', abs(pk(2) - pk(3)) / pk(3), 1e-2);

% 23. Parameter validation rejects invalid inputs
nbad = 0;
c = P.rlc; c.L_H = -1;               nbad = nbad + raises(@() rlc_model([0;1;2], [0;0;0], c, 1));
d = P.dist; d.duration_s = 0;        nbad = nbad + raises(@() geomagnetic_model(d));
bad = struct('resistivity_ohm_m', -5, 'thickness_m', NaN);
                                     nbad = nbad + raises(@() surface_impedance(1e-3, bad));
nn = P.net; nn.R_ground_A_ohm = -1;  nbad = nbad + raises(@() gic_model(1, 0, nn));
R(end+1,:) = chk('Parameter validation rejects invalid inputs', 4 - nbad, 0);

ok = [R{:, 4}];
fprintf('\n%d/%d checks passed\n', sum(ok), numel(ok));
results = cell2table(R, 'VariableNames', {'check', 'error', 'tolerance', 'pass'});
end

function row = chk(name, err, tol)
ok = err <= tol;
if ok, tag = 'PASS'; else, tag = 'FAIL'; end
fprintf('[%s] %-58s err=%.3e tol=%.0e\n', tag, name, err, tol);
row = {name, err, tol, ok};
end

function r = raises(fn)
try
    fn(); r = 0;
catch err
    r = double(strcmp(err.identifier, 'gic:param'));
end
end
