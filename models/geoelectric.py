"""Geoelectric field from geomagnetic variations: plane-wave method over a
1-D layered earth (frequency domain).

    Ex(w) =  Z(w) By(w) / mu0
    Ey(w) = -Z(w) Bx(w) / mu0

Z(w) is the surface impedance from the standard layer recursion
(time convention e^{+jwt}, k_n = sqrt(j w mu0 / rho_n)).
E is NOT taken as -dB/dt: the earth's conductivity sets both magnitude and
phase (uniform half-space: |Z| = sqrt(w mu0 rho), phase +45 deg).
Assumptions: horizontally uniform source field, 1-D (layered) conductivity.
Coastal or strongly 3-D geology requires measured MT impedance tensors.
"""
from dataclasses import dataclass, asdict
import numpy as np

MU0 = 4e-7 * np.pi  # H/m


@dataclass
class EarthLayer:
    resistivity_ohm_m: float
    thickness_m: float | None = None  # None -> bottom half-space


# Illustrative 3-layer model (NOT a specific region). For real studies,
# use published regional 1-D models or measured MT impedances.
DEFAULT_EARTH = [EarthLayer(1000.0, 20e3), EarthLayer(100.0, 80e3), EarthLayer(10.0, None)]


def validate_layers(layers):
    if not layers or layers[-1].thickness_m is not None:
        raise ValueError("last layer must be a half-space (thickness None)")
    for ly in layers:
        if ly.resistivity_ohm_m <= 0:
            raise ValueError("resistivity must be > 0")
    for ly in layers[:-1]:
        if ly.thickness_m is None or ly.thickness_m <= 0:
            raise ValueError("upper layers need positive thickness")


def surface_impedance(freq_hz, layers):
    """Complex surface impedance Z (ohm) at the given frequencies; Z(0)=0."""
    validate_layers(layers)
    f = np.atleast_1d(np.asarray(freq_hz, float))
    Z = np.zeros(f.shape, complex)
    nz = f > 0
    jwm = 1j * 2 * np.pi * f[nz] * MU0
    k = np.sqrt(jwm / layers[-1].resistivity_ohm_m)
    Zn = jwm / k
    for ly in reversed(layers[:-1]):
        k = np.sqrt(jwm / ly.resistivity_ohm_m)
        eta = jwm / k
        r = (eta - Zn) / (eta + Zn)
        e = np.exp(-2 * k * ly.thickness_m)
        Zn = eta * (1 - r * e) / (1 + r * e)
    Z[nz] = Zn
    return Z


def _convolve(b_nT, dt, layers, pad):
    """pad='quiet': record starts from a quiet baseline (synthetic storms).
    Prepends n quiet samples and appends a slow linear taper back to the
    baseline so the earth's long memory does not wrap around.
    pad='mirror': even extension, for imported records that do not start
    quiet; the first/last ~10 % of the output should then be discarded."""
    n = len(b_nT)
    x = (np.asarray(b_nT, float) - b_nT[0]) * 1e-9  # T, baseline removed
    if pad == "quiet":
        xx = np.concatenate([np.zeros(n), x, x[-1] * np.linspace(1, 0, 2 * n)])
        start = n
    elif pad == "mirror":
        xx, start = np.concatenate([x, x[::-1]]), 0
    else:
        raise ValueError("pad must be 'quiet' or 'mirror'")
    N = len(xx)
    X = np.fft.rfft(xx)
    f = np.fft.rfftfreq(N, dt)
    e = np.fft.irfft(surface_impedance(f, layers) / MU0 * X, N)
    return e[start:start + n] * 1e3  # V/km


def geoelectric_field(t, bx_nT, by_nT, layers=DEFAULT_EARTH, pad="quiet"):
    """Return (Ex, Ey) in V/km (north, east)."""
    t = np.asarray(t, float)
    d = np.diff(t)
    if not np.allclose(d, d[0], rtol=1e-6):
        raise ValueError("time grid must be uniform")
    return _convolve(by_nT, d[0], layers, pad), -_convolve(bx_nT, d[0], layers, pad)


def layers_to_dict(layers):
    return [asdict(ly) for ly in layers]
