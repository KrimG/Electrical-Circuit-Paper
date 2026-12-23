function [t, bx, by] = load_geomag_csv(path, dt_s)
%LOAD_GEOMAG_CSV Import measured data (columns time_s, Bx_nT, By_nT), resample uniformly.
%   Gaps are linearly interpolated; judge whether that is acceptable for your data.
%   Use geoelectric_model(..., 'mirror') for records that do not start quiet.
T = readtable(path);
T = rmmissing(T(:, {'time_s', 'Bx_nT', 'By_nT'}));
T = sortrows(T, 'time_s');
ts = T.time_s;
if nargin < 2 || isempty(dt_s), dt_s = median(diff(ts)); end
t = (0:dt_s:(ts(end) - ts(1) + dt_s/2))';
bx = interp1(ts, T.Bx_nT, t + ts(1), 'linear');
by = interp1(ts, T.By_nT, t + ts(1), 'linear');
end
