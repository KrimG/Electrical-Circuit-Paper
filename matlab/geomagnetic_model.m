function [t, bx, by] = geomagnetic_model(d)
%GEOMAGNETIC_MODEL Synthetic horizontal geomagnetic field (nT) on a uniform grid.
%   [t, bx, by] = geomagnetic_model(d)  with d = default_params().dist
%   bx: geographic north, by: geographic east. Profiles: storm|step|gaussian|sinusoid.
%   Synthetic cases are hypothetical inputs, not reproductions of real storms.
validate_disturbance(d);
T = disturbance_end_time(d);
n = ceil((T + d.dt_s/2) / d.dt_s);          % same sample count as numpy.arange
t = (0:n-1)' * d.dt_s;
s = d.amplitude_nT * envelope(t, d);
az = deg2rad(d.azimuth_deg);
bx = d.background_nT(1) + s * cos(az);
by = d.background_nT(2) + s * sin(az);
end

function s = envelope(t, d)
t0 = d.onset_s; D = d.duration_s;
switch d.profile
    case {'storm', 'step'}
        rise = 0.5 * (1 + tanh((t - t0 - 2*d.rise_time_s) / d.rise_time_s));
        if strcmp(d.profile, 'step')
            s = rise; return
        end
        t1 = t0 + D;
        rec = ones(size(t));
        k = t >= t1;
        rec(k) = exp(-(t(k) - t1) / d.recovery_time_s);
        s = rise .* rec;
    case 'gaussian'
        s = exp(-0.5 * ((t - (t0 + D/2)) / (D/6)).^2);
    case 'sinusoid'
        inside = (t >= t0) & (t <= t0 + D);
        w = zeros(size(t));
        w(inside) = sin(pi * (t(inside) - t0) / D).^2;
        s = w .* sin(2*pi*(t - t0) / d.period_s);
end
end

function validate_disturbance(d)
if ~any(strcmp(d.profile, {'storm', 'step', 'gaussian', 'sinusoid'}))
    error('gic:param', 'profile must be storm, step, gaussian or sinusoid');
end
names = {'duration_s', 'rise_time_s', 'recovery_time_s', 'period_s', 'dt_s'};
for k = 1:numel(names)
    if d.(names{k}) <= 0
        error('gic:param', '%s must be > 0', names{k});
    end
end
if d.onset_s < 0, error('gic:param', 'onset_s must be >= 0'); end
end
