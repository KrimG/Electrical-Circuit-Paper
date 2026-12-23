function model_creation()
%MODEL_CREATION Build the Simulink models gic_series.slx and gic_parallel.slx.
%   Standard Simulink blocks only (no Simscape, no toolboxes).
%
%   Signal chain (same as matlab/rlc_model.m):
%     Ex(t),Ey(t) -> [GIC_Network] V_geo = Ex*Lx + Ey*Ly  (Lx,Ly in km)
%                 -> [Mitigation]  supplies loop R_total and 1/C (series model)
%                 -> [RLC_Series | RLC_Parallel]  flux-linkage state equations
%                 -> [Measurement] To Workspace logs
%
%   SCOPE NOTE: the B(t) -> E(t) step is an FFT convolution with a layered-earth
%   impedance. It is not realisable with standard blocks, so E(t) is computed once
%   in MATLAB (geoelectric_model.m) and read in via From Workspace. Everything
%   downstream (V_geo, GIC network, RLC dynamics, mitigation, metrics) runs in
%   Simulink.
%
%   Model parameters are workspace variables set per run by simulate_gic.m
%   (Simulink.SimulationInput). Do not press Run in the editor without defining them.
here = fileparts(mfilename('fullpath'));
build_series(here);
build_parallel(here);
fprintf('Built gic_series.slx and gic_parallel.slx in %s\n', here);
end

% ------------------------------------------------------------------ series
function build_series(here)
mdl = 'gic_series';
fresh_model(mdl);

ab('simulink/Sources/From Workspace', [mdl '/Ex_in'], [30 40 110 70], ...
    'VariableName', 'ex_ts', 'Interpolate', 'on', 'OutputAfterFinalValue', 'Holding final value');
ab('simulink/Sources/From Workspace', [mdl '/Ey_in'], [30 110 110 140], ...
    'VariableName', 'ey_ts', 'Interpolate', 'on', 'OutputAfterFinalValue', 'Holding final value');

% --- GIC network: V_geo = sum(E . L), I_qs = V_geo / R_eq
g = [mdl '/GIC_Network'];
make_sub(g, [180 60 300 130], {'Ex', 'Ey'}, {'V_geo', 'I_qs'});
ab('simulink/Math Operations/Gain', [g '/Gx'], [120 30 170 60], 'Gain', 'Lx_km');
ab('simulink/Math Operations/Gain', [g '/Gy'], [120 100 170 130], 'Gain', 'Ly_km');
ab('simulink/Math Operations/Sum', [g '/Sv'], [220 55 250 110], 'Inputs', '++');
ab('simulink/Math Operations/Gain', [g '/Gq'], [300 130 350 160], 'Gain', 'invReq');
ln(g, 'Ex/1', 'Gx/1'); ln(g, 'Ey/1', 'Gy/1');
ln(g, 'Gx/1', 'Sv/1'); ln(g, 'Gy/1', 'Sv/2');
ln(g, 'Sv/1', 'V_geo/1'); ln(g, 'Sv/1', 'Gq/1'); ln(g, 'Gq/1', 'I_qs/1');

% --- Mitigation: loop resistance and 1/C seen by the series loop
m = [mdl '/Mitigation'];
make_sub(m, [180 180 300 240], {}, {'R_total', 'invC'});
ab('simulink/Sources/Constant', [m '/Rc'], [60 30 120 60], 'Value', 'R_loop');
ab('simulink/Sources/Constant', [m '/Cc'], [60 100 120 130], 'Value', 'invC');
ln(m, 'Rc/1', 'R_total/1'); ln(m, 'Cc/1', 'invC/1');

% --- Series RLC loop
r = [mdl '/RLC_Series'];
make_sub(r, [400 60 540 150], {'V', 'R', 'invC'}, {'i', 'vC'});
ab('simulink/Math Operations/Sum', [r '/SumL'], [150 40 180 110], 'Inputs', '+--');
ab('simulink/Continuous/Integrator', [r '/IntLam'], [220 55 260 95], 'InitialCondition', 'lam0');
add_flux_to_current(r, 'IntLam/1');                       % creates block 'SumI' -> i
ab('simulink/Math Operations/Product', [r '/ProdR'], [360 140 400 180]);
ab('simulink/Math Operations/Product', [r '/ProdC'], [360 220 400 260]);
ab('simulink/Continuous/Integrator', [r '/IntV'], [440 220 480 260], 'InitialCondition', 'vC0');
ln(r, 'V/1', 'SumL/1');
ln(r, 'R/1', 'ProdR/1'); ln(r, 'SumI/1', 'ProdR/2'); ln(r, 'ProdR/1', 'SumL/2');
ln(r, 'IntV/1', 'SumL/3');
ln(r, 'SumL/1', 'IntLam/1');
ln(r, 'invC/1', 'ProdC/1'); ln(r, 'SumI/1', 'ProdC/2'); ln(r, 'ProdC/1', 'IntV/1');
ln(r, 'SumI/1', 'i/1'); ln(r, 'IntV/1', 'vC/1');

% --- Measurement
tw(mdl, 'Log_i',   'log_i',   [620 60 680 80]);
tw(mdl, 'Log_vC',  'log_vC',  [620 110 680 130]);
tw(mdl, 'Log_V',   'log_V',   [620 160 680 180]);
tw(mdl, 'Log_Iqs', 'log_Iqs', [620 210 680 230]);

ln(mdl, 'Ex_in/1', 'GIC_Network/1'); ln(mdl, 'Ey_in/1', 'GIC_Network/2');
ln(mdl, 'GIC_Network/1', 'RLC_Series/1');
ln(mdl, 'Mitigation/1', 'RLC_Series/2'); ln(mdl, 'Mitigation/2', 'RLC_Series/3');
ln(mdl, 'RLC_Series/1', 'Log_i/1'); ln(mdl, 'RLC_Series/2', 'Log_vC/1');
ln(mdl, 'GIC_Network/1', 'Log_V/1'); ln(mdl, 'GIC_Network/2', 'Log_Iqs/1');

configure(mdl, 'ode45');
save_system(mdl, fullfile(here, [mdl '.slx'])); close_system(mdl, 0);
end

% ---------------------------------------------------------------- parallel
function build_parallel(here)
mdl = 'gic_parallel';
fresh_model(mdl);

ab('simulink/Sources/From Workspace', [mdl '/Ex_in'], [30 40 110 70], ...
    'VariableName', 'ex_ts', 'Interpolate', 'on', 'OutputAfterFinalValue', 'Holding final value');
ab('simulink/Sources/From Workspace', [mdl '/Ey_in'], [30 110 110 140], ...
    'VariableName', 'ey_ts', 'Interpolate', 'on', 'OutputAfterFinalValue', 'Holding final value');

g = [mdl '/GIC_Network'];
make_sub(g, [180 60 300 130], {'Ex', 'Ey'}, {'V_geo', 'I_qs'});
ab('simulink/Math Operations/Gain', [g '/Gx'], [120 30 170 60], 'Gain', 'Lx_km');
ab('simulink/Math Operations/Gain', [g '/Gy'], [120 100 170 130], 'Gain', 'Ly_km');
ab('simulink/Math Operations/Sum', [g '/Sv'], [220 55 250 110], 'Inputs', '++');
ab('simulink/Math Operations/Gain', [g '/Gq'], [300 130 350 160], 'Gain', 'invReq');
ln(g, 'Ex/1', 'Gx/1'); ln(g, 'Ey/1', 'Gy/1');
ln(g, 'Gx/1', 'Sv/1'); ln(g, 'Gy/1', 'Sv/2');
ln(g, 'Sv/1', 'V_geo/1'); ln(g, 'Sv/1', 'Gq/1'); ln(g, 'Gq/1', 'I_qs/1');

% Parallel topology: is = (V-v)/Rs, Cs dv/dt = is - iL - v/Rp, dlam/dt = v - RL iL
% (The project's mitigations act on the series GIC loop; none modify this topology.)
r = [mdl '/RLC_Parallel'];
make_sub(r, [400 60 540 150], {'V'}, {'iL', 'v', 'i_source'});
ab('simulink/Math Operations/Sum', [r '/SumS'], [100 30 130 80], 'Inputs', '+-');
ab('simulink/Math Operations/Gain', [r '/GRs'], [160 40 210 70], 'Gain', 'invRs');
ab('simulink/Math Operations/Sum', [r '/SumN'], [250 120 280 190], 'Inputs', '+--');
ab('simulink/Math Operations/Gain', [r '/GRp'], [200 230 250 260], 'Gain', 'invRp');
ab('simulink/Math Operations/Gain', [r '/GCs'], [310 140 360 170], 'Gain', 'invCs');
ab('simulink/Continuous/Integrator', [r '/IntV'], [390 140 430 170], 'InitialCondition', 'v0');
ab('simulink/Math Operations/Sum', [r '/SumF'], [250 300 280 350], 'Inputs', '+-');
ab('simulink/Math Operations/Gain', [r '/GRL'], [200 380 250 410], 'Gain', 'R_L');
ab('simulink/Continuous/Integrator', [r '/IntLam'], [320 310 360 340], 'InitialCondition', 'lam0');
add_flux_to_current(r, 'IntLam/1');
ln(r, 'V/1', 'SumS/1'); ln(r, 'IntV/1', 'SumS/2'); ln(r, 'SumS/1', 'GRs/1');
ln(r, 'GRs/1', 'SumN/1'); ln(r, 'SumI/1', 'SumN/2');
ln(r, 'IntV/1', 'GRp/1'); ln(r, 'GRp/1', 'SumN/3');
ln(r, 'SumN/1', 'GCs/1'); ln(r, 'GCs/1', 'IntV/1');
ln(r, 'IntV/1', 'SumF/1'); ln(r, 'SumI/1', 'GRL/1'); ln(r, 'GRL/1', 'SumF/2');
ln(r, 'SumF/1', 'IntLam/1');
ln(r, 'SumI/1', 'iL/1'); ln(r, 'IntV/1', 'v/1'); ln(r, 'GRs/1', 'i_source/1');

tw(mdl, 'Log_iL',  'log_iL',  [620 60 680 80]);
tw(mdl, 'Log_v',   'log_v',   [620 110 680 130]);
tw(mdl, 'Log_is',  'log_is',  [620 160 680 180]);
tw(mdl, 'Log_V',   'log_V',   [620 210 680 230]);
tw(mdl, 'Log_Iqs', 'log_Iqs', [620 260 680 280]);

ln(mdl, 'Ex_in/1', 'GIC_Network/1'); ln(mdl, 'Ey_in/1', 'GIC_Network/2');
ln(mdl, 'GIC_Network/1', 'RLC_Parallel/1');
ln(mdl, 'RLC_Parallel/1', 'Log_iL/1'); ln(mdl, 'RLC_Parallel/2', 'Log_v/1');
ln(mdl, 'RLC_Parallel/3', 'Log_is/1');
ln(mdl, 'GIC_Network/1', 'Log_V/1'); ln(mdl, 'GIC_Network/2', 'Log_Iqs/1');

configure(mdl, 'ode15s');
save_system(mdl, fullfile(here, [mdl '.slx'])); close_system(mdl, 0);
end

% ----------------------------------------------------------------- helpers
function add_flux_to_current(s, lamSrc)
% i = f(lam), piecewise linear: slope 1/L below lam_sat, 1/L_sat above.
% Implemented as  i = lam/L_sat + (1/L - 1/L_sat) * sat(lam, +-lam_sat).
% Linear case: workspace sets L_sat = L and lam_sat = 1e30.
ab('simulink/Discontinuities/Saturation', [s '/SatLam'], [300 20 340 50], ...
    'UpperLimit', 'lam_sat', 'LowerLimit', '-lam_sat');
ab('simulink/Math Operations/Gain', [s '/GdInv'], [370 20 420 50], 'Gain', 'dInv');
ab('simulink/Math Operations/Gain', [s '/GinvLs'], [370 80 420 110], 'Gain', 'invLsat');
ab('simulink/Math Operations/Sum', [s '/SumI'], [450 40 480 100], 'Inputs', '++');
ln(s, lamSrc, 'SatLam/1'); ln(s, lamSrc, 'GinvLs/1');
ln(s, 'SatLam/1', 'GdInv/1');
ln(s, 'GdInv/1', 'SumI/1'); ln(s, 'GinvLs/1', 'SumI/2');
end

function fresh_model(mdl)
if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);
end

function configure(mdl, solver)
set_param(mdl, 'SolverType', 'Variable-step', 'Solver', solver, ...
    'RelTol', '1e-8', 'AbsTol', '1e-9', 'MaxStep', '1', ...
    'StartTime', '0', 'StopTime', '600', 'SaveOutput', 'off');
end

function make_sub(path, pos, ins, outs)
add_block('simulink/Ports & Subsystems/Subsystem', path, 'Position', pos);
Simulink.SubSystem.deleteContents(path);
for k = 1:numel(ins)
    add_block('simulink/Sources/In1', [path '/' ins{k}], 'Port', num2str(k), ...
        'Position', [20 30 + 70*(k-1) 50 44 + 70*(k-1)]);
end
for k = 1:numel(outs)
    add_block('simulink/Sinks/Out1', [path '/' outs{k}], 'Port', num2str(k), ...
        'Position', [560 30 + 70*(k-1) 590 44 + 70*(k-1)]);
end
end

function ab(src, dst, pos, varargin)
add_block(src, dst, 'Position', pos, varargin{:});
end

function ln(sys, a, b)
add_line(sys, a, b, 'autorouting', 'on');
end

function tw(mdl, name, var, pos)
ab('simulink/Sinks/To Workspace', [mdl '/' name], pos, 'VariableName', var, ...
    'SaveFormat', 'Timeseries', 'SampleTime', '-1');
end
