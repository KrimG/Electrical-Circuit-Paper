function [ex, ey] = geoelectric_model(t, bx, by, layers, pad)
%GEOELECTRIC_MODEL Plane-wave method: Ex = Z By/mu0, Ey = -Z Bx/mu0 (V/km).
%   pad = 'quiet' (default, synthetic records starting from quiet baseline)
%       | 'mirror' (imported records; discard first/last ~10 % of output)
%   Identical algorithm to models/geoelectric.py (verified to ~1e-14).
if nargin < 5, pad = 'quiet'; end
t = t(:);
d = diff(t);
if any(abs(d - d(1)) > 1e-8 + 1e-6 * abs(d(1)))
    error('gic:param', 'time grid must be uniform');
end
ex =  convolve_field(by, d(1), layers, pad);
ey = -convolve_field(bx, d(1), layers, pad);
end

function e = convolve_field(b, dt, layers, pad)
mu0 = 4e-7 * pi;
b = b(:);
n = numel(b);
x = (b - b(1)) * 1e-9;                          % T, baseline removed
switch pad
    case 'quiet'
        xx = [zeros(n, 1); x; x(end) * linspace(1, 0, 2*n)'];
        start = n;
    case 'mirror'
        xx = [x; flipud(x)];
        start = 0;
    otherwise
        error('gic:param', 'pad must be quiet or mirror');
end
N = numel(xx);                                   % always even here
nh = N/2 + 1;
X = fft(xx);
f = (0:nh-1)' / (N * dt);
Y = complex(zeros(N, 1));
Y(1:nh) = surface_impedance(f, layers) / mu0 .* X(1:nh);
Y(nh) = real(Y(nh));                             % as numpy irfft (Nyquist bin)
Y(nh+1:N) = conj(Y(N/2:-1:2));                   % Hermitian symmetry
e = ifft(Y, 'symmetric') * 1e3;                  % V/m -> V/km
e = e(start+1:start+n);
end
