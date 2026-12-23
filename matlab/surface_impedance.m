function Z = surface_impedance(f, layers)
%SURFACE_IMPEDANCE 1-D layered-earth surface impedance Z(f) in ohm (e^{+jwt}); Z(0)=0.
%   layers: struct array (resistivity_ohm_m, thickness_m); last thickness NaN.
validate_layers(layers);
mu0 = 4e-7 * pi;
f = f(:);
Z = complex(zeros(size(f)));
nz = f > 0;
jwm = 1i * 2*pi * f(nz) * mu0;
k = sqrt(jwm / layers(end).resistivity_ohm_m);
Zn = jwm ./ k;
for m = numel(layers)-1:-1:1
    k = sqrt(jwm / layers(m).resistivity_ohm_m);
    eta = jwm ./ k;
    r = (eta - Zn) ./ (eta + Zn);
    e = exp(-2 * k * layers(m).thickness_m);
    Zn = eta .* (1 - r .* e) ./ (1 + r .* e);
end
Z(nz) = Zn;
end

function validate_layers(layers)
if isempty(layers) || ~isnan(layers(end).thickness_m)
    error('gic:param', 'last layer must be a half-space (thickness NaN)');
end
if any([layers.resistivity_ohm_m] <= 0)
    error('gic:param', 'resistivity must be > 0');
end
h = [layers(1:end-1).thickness_m];
if any(isnan(h) | h <= 0)
    error('gic:param', 'upper layers need positive thickness');
end
end
