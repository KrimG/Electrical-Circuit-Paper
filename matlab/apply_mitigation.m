function [net, rlc] = apply_mitigation(name, net, rlc, overrides)
%APPLY_MITIGATION Return modified network/RLC configs for a named mitigation.
%   overrides: optional struct of parameter overrides (e.g. struct('R_add_ohm', 5)).
M = mitigation_catalog();
if ~isfield(M, name), error('gic:param', 'unknown mitigation %s', name); end
p = M.(name).params;
if nargin >= 4 && ~isempty(overrides)
    f = fieldnames(overrides);
    for k = 1:numel(f), p.(f{k}) = overrides.(f{k}); end
end
if ~strcmp(rlc.topology, 'series') && ~strcmp(name, 'none')
    error('gic:param', 'mitigations are defined for the series GIC loop');
end
if any(strcmp(name, {'neutral_resistor', 'grounding_resistance_change'})) && ~isempty(rlc.R_ohm)
    error('gic:param', 'set rlc.R_ohm = [] so R follows the network model');
end
switch name
    case 'neutral_blocking_capacitor'
        rlc.C_F = add_series_c(rlc.C_F, p.C_block_F);
    case 'series_line_capacitor'
        rlc.C_F = add_series_c(rlc.C_F, p.C_line_F);
    case 'neutral_resistor'
        net.R_neutral_extra_ohm = net.R_neutral_extra_ohm + p.R_add_ohm;
    case 'grounding_resistance_change'
        net.R_ground_A_ohm = net.R_ground_A_ohm * p.ground_factor;
        net.R_ground_B_ohm = net.R_ground_B_ohm * p.ground_factor;
end
end

function C = add_series_c(C0, c)
if isempty(C0), C = c; else, C = 1 / (1/C0 + 1/c); end
end
