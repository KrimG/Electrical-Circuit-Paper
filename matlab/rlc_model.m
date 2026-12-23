function out = rlc_model(t, vgeo, cfg, Req)
%RLC_MODEL Dynamic GIC-loop model driven by V_geo(t) (neutral-referred).
%  SERIES:   dlam/dt = V - R i - vC,  C dvC/dt = i,  i = f(lam)
%            (no C -> steady i = V/R; with C -> DC blocked, vC -> V)
%  PARALLEL: is = (V - v)/Rs, Cs dv/dt = is - iL - v/Rp, dlam/dt = v - RL iL
%  NONLINEAR option: piecewise lambda-i curve (DC-bias saturation proxy only;
%  no half-cycle AC saturation, harmonics or reactive power).
%  Matches models/rlc_model.py.
validate_rlc(cfg);
t = t(:); vgeo = vgeo(:);
if numel(t) < 3, error('gic:param', 'need at least 3 time samples'); end
R = cfg.R_ohm;
if strcmp(cfg.topology, 'series') && isempty(R)
    if nargin < 4 || isempty(Req) || Req <= 0
        error('gic:param', 'series topology needs R_ohm or a network Req');
    end
    R = Req;
end
Vf = griddedInterpolant(t, vgeo, 'linear', 'nearest');
solver = cfg.solver;
if strcmp(solver, 'auto')
    if strcmp(cfg.topology, 'series'), solver = 'ode45'; else, solver = 'ode15s'; end
end
opts = odeset('RelTol', cfg.rtol, 'AbsTol', cfg.atol, 'MaxStep', min(diff(t)));

switch cfg.topology
    case 'series'
        C = cfg.C_F; hasC = ~isempty(C);
        rhs = @(tt, y) series_rhs(tt, y, Vf, R, C, hasC, cfg);
        y0 = [current_to_flux(cfg.i0_A, cfg); hasC * cfg.v0_V];
    case 'parallel'
        rhs = @(tt, y) parallel_rhs(tt, y, Vf, cfg);
        y0 = [current_to_flux(cfg.i0_A, cfg); cfg.v0_V];
end
[tout, Y] = feval(solver, rhs, t, y0, opts);
if numel(tout) ~= numel(t) || abs(tout(end) - t(end)) > 1e-9 * max(1, abs(t(end)))
    error('gic:solver', 'ODE solver stopped at t = %g s', tout(end));
end
lam = Y(:, 1); x = Y(:, 2);
i = flux_to_current(lam, cfg);
out = struct('t', t, 'v_geo', vgeo, 'lambda', lam, 'solver', solver);
if strcmp(cfg.topology, 'series')
    out.i = i; out.v_C = x; out.v_R = R * i; out.v_L = vgeo - R * i - x; out.R = R;
else
    out.i_L = i; out.v_node = x;
    out.i_source = (vgeo - x) / cfg.R_source_ohm; out.i = out.i_source;
end
end

function dy = series_rhs(tt, y, Vf, R, C, hasC, cfg)
i = flux_to_current(y(1), cfg);
if hasC, dvc = i / C; else, dvc = 0; end
dy = [Vf(tt) - R * i - y(2); dvc];
end

function dy = parallel_rhs(tt, y, Vf, cfg)
iL = flux_to_current(y(1), cfg);
v = y(2);
dy = [v - cfg.R_L_ohm * iL;
      ((Vf(tt) - v) / cfg.R_source_ohm - iL - v / cfg.R_shunt_ohm) / cfg.C_shunt_F];
end

function i = flux_to_current(lam, cfg)
if ~cfg.nonlinear
    i = lam / cfg.L_H; return
end
a = abs(lam); ls = cfg.lambda_sat_Wb; isat = ls / cfg.L_H;
i = sign(lam) .* ((a <= ls) .* (a / cfg.L_H) + (a > ls) .* (isat + (a - ls) / cfg.L_sat_H));
end

function lam = current_to_flux(i, cfg)
if ~cfg.nonlinear
    lam = cfg.L_H * i; return
end
isat = cfg.lambda_sat_Wb / cfg.L_H; a = abs(i);
if a <= isat
    lam = sign(i) * cfg.L_H * a;
else
    lam = sign(i) * (cfg.lambda_sat_Wb + (a - isat) * cfg.L_sat_H);
end
end

function validate_rlc(c)
if ~any(strcmp(c.topology, {'series', 'parallel'}))
    error('gic:param', 'topology must be series or parallel');
end
if c.L_H <= 0, error('gic:param', 'L_H must be > 0'); end
if ~isempty(c.R_ohm) && c.R_ohm <= 0, error('gic:param', 'R_ohm must be > 0'); end
if ~isempty(c.C_F) && c.C_F <= 0, error('gic:param', 'C_F must be > 0 or empty'); end
if strcmp(c.topology, 'parallel') && ...
        min([c.R_source_ohm, c.R_L_ohm, c.R_shunt_ohm, c.C_shunt_F]) <= 0
    error('gic:param', 'parallel parameters must be > 0');
end
if c.nonlinear && (c.lambda_sat_Wb <= 0 || c.L_sat_H <= 0 || c.L_sat_H > c.L_H)
    error('gic:param', 'need lambda_sat > 0 and 0 < L_sat <= L');
end
if ~any(strcmp(c.solver, {'auto', 'ode45', 'ode15s', 'ode23t', 'ode23s'}))
    error('gic:param', 'unsupported solver %s', c.solver);
end
end
