function export_results(stem, res, met, configs)
%EXPORT_RESULTS Write <stem>.csv (same columns as Python) and <stem>_meta.json.
writetable(res, [stem '.csv']);
meta.created_utc = char(datetime('now', 'TimeZone', 'UTC', ...
    'Format', 'yyyy-MM-dd''T''HH:mm:ss''Z'''));
meta.environment = ['MATLAB ' version];
meta.metrics = met;
meta.configs = configs;
meta.units = struct('t', 's', 'B', 'nT', 'E', 'V/km', 'V', 'V', ...
    'I', 'A (neutral, = 3 x per-phase)');
fid = fopen([stem '_meta.json'], 'w');
if fid < 0, error('gic:io', 'cannot write %s_meta.json', stem); end
cleanup = onCleanup(@() fclose(fid));
fprintf(fid, '%s', jsonencode(meta, 'PrettyPrint', true));
end
