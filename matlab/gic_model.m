function [V, I_neutral, I_phase, Req] = gic_model(ex, ey, net)
%GIC_MODEL Driving voltage and quasi-static GIC for a line between two grounded-wye
%   transformers. Uniform field, straight segments [length_km, azimuth_deg]:
%   V = sum(Ex L cos(az) + Ey L sin(az)),  I_neutral = V/Req,  I_phase = I_neutral/3
validate_network(net);
L = net.segments(:, 1); az = deg2rad(net.segments(:, 2));
V = ex * sum(L .* cos(az)) + ey * sum(L .* sin(az));
Req = gic_Req(net);
I_neutral = V / Req;
I_phase = I_neutral / 3;
end

function validate_network(net)
if any(net.segments(:, 1) <= 0)
    error('gic:param', 'segment length must be > 0');
end
fn = fieldnames(net);
for k = 1:numel(fn)
    if startsWith(fn{k}, 'R_') && net.(fn{k}) < 0
        error('gic:param', '%s must be >= 0', fn{k});
    end
end
if gic_Req(net) <= 0, error('gic:param', 'Req must be > 0'); end
end
