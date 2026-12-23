function T = disturbance_end_time(d)
%DISTURBANCE_END_TIME Simulation end time (s); matches Python DisturbanceConfig.end_time.
if ~isempty(d.t_end_s)
    T = d.t_end_s;
elseif strcmp(d.profile, 'storm')
    T = d.onset_s + d.duration_s + 4 * d.recovery_time_s;
else
    T = d.onset_s + d.duration_s + 0.25 * d.duration_s;
end
end
