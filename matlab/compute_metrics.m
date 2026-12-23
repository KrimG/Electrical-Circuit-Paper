function m = compute_metrics(t, i, vdev, t_dist_end, band)
%COMPUTE_METRICS Metrics computable from this model (same definitions as Python).
%   Settling time is NaN if the response has not settled inside the window.
if nargin < 5, band = 0.02; end
t = t(:); i = i(:); vdev = vdev(:);
m.peak_current_A = max(abs(i));
m.rms_current_A = sqrt(trapz(t, i.^2) / (t(end) - t(1)));
m.peak_voltage_deviation_V = max(abs(vdev));
ts = NaN;
if nargin >= 4 && ~isempty(t_dist_end)
    final = i(end);
    tol = band * max(m.peak_current_A, 1e-12);
    tail = i(floor(0.95 * numel(i)) + 1:end);
    if max(tail) - min(tail) < tol
        idx = find(abs(i - final) > tol & t >= t_dist_end, 1, 'last');
        if isempty(idx), ts = 0; else, ts = t(idx) - t_dist_end; end
    end
end
m.settling_time_after_disturbance_s = ts;
end
