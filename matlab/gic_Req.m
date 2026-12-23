function Req = gic_Req(net)
%GIC_REQ Neutral-referred DC equivalent resistance of the line loop (ohm).
%   Req = R_line/3 + (R_wA + R_wB)/3 + R_gA + R_gB + R_neutral_extra
Lkm = sum(net.segments(:, 1));
Req = net.R_line_ohm_per_km * Lkm / 3 ...
    + (net.R_winding_A_ohm + net.R_winding_B_ohm) / 3 ...
    + net.R_ground_A_ohm + net.R_ground_B_ohm + net.R_neutral_extra_ohm;
end
