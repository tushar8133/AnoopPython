import numpy as np
from scipy.constants import c, mu_0
from scipy.optimize import least_squares


def _layer_matrix(epsilon_r, thickness_m, omega, cutoff_wavenumber):
    free_space_wavenumber = omega / c
    propagation_constant = np.sqrt(
        cutoff_wavenumber**2 - epsilon_r * free_space_wavenumber**2 + 0j
    )
    wave_impedance = 1j * omega * mu_0 / propagation_constant
    phase = propagation_constant * thickness_m
    return np.array(
        (
            (
                np.cosh(phase),
                wave_impedance * np.sinh(phase),
            ),
            (
                np.sinh(phase) / wave_impedance,
                np.cosh(phase),
            ),
        ),
        dtype=complex,
    )


def _calculate_stack_sparameters(
    frequency_hz,
    epsilon_a,
    epsilon_b,
    cutoff_frequency_hz,
    thickness_a_m,
    thickness_b_m,
    holder_length_m,
    reference_impedance_ohm=50.0,
):
    """Model the Port 1 -> A -> B -> air -> Port 2 TE10 stack with mu_r=1."""
    omega = 2 * np.pi * frequency_hz
    cutoff_wavenumber = 2 * np.pi * cutoff_frequency_hz / c
    air_length_m = holder_length_m - thickness_a_m - thickness_b_m

    transfer_matrix = (
        _layer_matrix(
            epsilon_a,
            thickness_a_m,
            omega,
            cutoff_wavenumber,
        )
        @ _layer_matrix(
            epsilon_b,
            thickness_b_m,
            omega,
            cutoff_wavenumber,
        )
        @ _layer_matrix(
            1.0 + 0j,
            air_length_m,
            omega,
            cutoff_wavenumber,
        )
    )
    a, b = transfer_matrix[0]
    c_value, d = transfer_matrix[1]
    denominator = (
        a
        + b / reference_impedance_ohm
        + c_value * reference_impedance_ohm
        + d
    )
    s11 = (
        a
        + b / reference_impedance_ohm
        - c_value * reference_impedance_ohm
        - d
    ) / denominator
    s21 = 2 / denominator
    s12 = s21
    s22 = (
        -a
        + b / reference_impedance_ohm
        - c_value * reference_impedance_ohm
        + d
    ) / denominator
    return s11, s21, s12, s22


def calculate_stack_sparameters(
    frequency_hz,
    epsilon_a,
    epsilon_b,
    cutoff_frequency_hz,
    thickness_a_m,
    thickness_b_m,
    holder_length_m,
    reference_impedance_ohm=50.0,
):
    """Model the forward S11/S21 parameters for the Port 1 -> A -> B stack."""
    s11, s21, _, _ = _calculate_stack_sparameters(
        frequency_hz,
        epsilon_a,
        epsilon_b,
        cutoff_frequency_hz,
        thickness_a_m,
        thickness_b_m,
        holder_length_m,
        reference_impedance_ohm,
    )
    return s11, s21


def _fit_residual(
    parameters,
    frequency_hz,
    measured_reflection,
    measured_transmission,
    cutoff_frequency_hz,
    thickness_a_m,
    thickness_b_m,
    holder_length_m,
    reference_impedance_ohm,
    measurement_direction,
):
    epsilon_a = complex(parameters[0], parameters[1])
    epsilon_b = complex(parameters[2], parameters[3])
    (
        calculated_s11,
        calculated_s21,
        calculated_s12,
        calculated_s22,
    ) = _calculate_stack_sparameters(
        frequency_hz,
        epsilon_a,
        epsilon_b,
        cutoff_frequency_hz,
        thickness_a_m,
        thickness_b_m,
        holder_length_m,
        reference_impedance_ohm,
    )
    if measurement_direction == "forward":
        calculated_reflection = calculated_s11
        calculated_transmission = calculated_s21
    else:
        calculated_reflection = calculated_s22
        calculated_transmission = calculated_s12
    differences = np.array(
        (
            calculated_reflection - measured_reflection,
            calculated_transmission - measured_transmission,
        )
    )
    return np.concatenate((differences.real, differences.imag))


def retrieve_two_layer_permittivity(
    frequencies_hz,
    s11_values,
    s21_values,
    cutoff_frequency_hz,
    thickness_a_m,
    thickness_b_m,
    holder_length_m,
    reference_impedances_ohm=50.0,
):
    """Retrieve passive permittivities using the Port 1 S11/S21 measurements."""
    return _retrieve_two_layer_permittivity(
        frequencies_hz,
        s11_values,
        s21_values,
        cutoff_frequency_hz,
        thickness_a_m,
        thickness_b_m,
        holder_length_m,
        reference_impedances_ohm,
        "forward",
    )


def retrieve_two_layer_permittivity_bidirectional(
    frequencies_hz,
    s11_values,
    s21_values,
    s12_values,
    s22_values,
    cutoff_frequency_hz,
    thickness_a_m,
    thickness_b_m,
    holder_length_m,
    reference_impedances_ohm=50.0,
):
    """Average permittivity retrieved from both directions of a two-port capture."""
    forward = _retrieve_two_layer_permittivity(
        frequencies_hz,
        s11_values,
        s21_values,
        cutoff_frequency_hz,
        thickness_a_m,
        thickness_b_m,
        holder_length_m,
        reference_impedances_ohm,
        "forward",
    )
    reverse = _retrieve_two_layer_permittivity(
        frequencies_hz,
        s22_values,
        s12_values,
        cutoff_frequency_hz,
        thickness_a_m,
        thickness_b_m,
        holder_length_m,
        reference_impedances_ohm,
        "reverse",
    )
    return (forward + reverse) / 2


def _retrieve_two_layer_permittivity(
    frequencies_hz,
    reflection_values,
    transmission_values,
    cutoff_frequency_hz,
    thickness_a_m,
    thickness_b_m,
    holder_length_m,
    reference_impedances_ohm,
    measurement_direction,
):
    """Retrieve layer permittivities from reflection/transmission at one port."""
    frequencies_hz = np.asarray(frequencies_hz, dtype=float)
    reflection_values = np.asarray(reflection_values, dtype=complex)
    transmission_values = np.asarray(transmission_values, dtype=complex)
    reference_impedances_ohm = np.asarray(
        reference_impedances_ohm,
        dtype=float,
    )
    if reference_impedances_ohm.ndim == 0:
        reference_impedances_ohm = np.full(
            frequencies_hz.shape,
            reference_impedances_ohm,
            dtype=float,
        )
    if (
        frequencies_hz.ndim != 1
        or reflection_values.shape != frequencies_hz.shape
        or transmission_values.shape != frequencies_hz.shape
        or reference_impedances_ohm.shape != frequencies_hz.shape
    ):
        raise ValueError(
            "Frequency, reflection, transmission, and reference impedance "
            "arrays must match."
        )
    if measurement_direction not in ("forward", "reverse"):
        raise ValueError("Measurement direction must be 'forward' or 'reverse'.")
    if not np.isfinite(cutoff_frequency_hz) or cutoff_frequency_hz <= 0:
        raise ValueError("Waveguide cutoff frequency must be greater than zero.")
    if (
        not np.isfinite(thickness_a_m)
        or not np.isfinite(thickness_b_m)
        or thickness_a_m <= 0
        or thickness_b_m <= 0
    ):
        raise ValueError("Both sample thicknesses must be greater than zero.")
    if not np.isfinite(holder_length_m) or holder_length_m <= 0:
        raise ValueError("Sample-holder length must be greater than zero.")
    if (
        not np.all(np.isfinite(reference_impedances_ohm))
        or np.any(reference_impedances_ohm <= 0)
    ):
        raise ValueError("S-parameter reference impedances must be finite and positive.")
    if thickness_a_m + thickness_b_m > holder_length_m:
        raise ValueError(
            "The two sample thicknesses cannot exceed the sample-holder length."
        )

    results = np.full(
        (len(frequencies_hz), 2),
        np.nan + 1j * np.nan,
        dtype=complex,
    )
    initial_guesses = (
        (2.0, -0.01, 2.0, -0.01),
        (2.0, -0.02, 4.0, -0.02),
        (4.0, -0.02, 2.0, -0.02),
        (4.0, -0.05, 6.0, -0.05),
        (8.0, -0.1, 8.0, -0.1),
    )
    bounds = (
        (1e-3, -200.0, 1e-3, -200.0),
        (200.0, 0.0, 200.0, 0.0),
    )
    previous_solution = None

    for index in np.argsort(frequencies_hz):
        frequency_hz = frequencies_hz[index]
        measured_reflection = reflection_values[index]
        measured_transmission = transmission_values[index]
        reference_impedance_ohm = reference_impedances_ohm[index]
        if (
            not np.isfinite(frequency_hz)
            or frequency_hz <= cutoff_frequency_hz
            or not np.isfinite(measured_reflection)
            or not np.isfinite(measured_transmission)
        ):
            continue

        guesses = (
            initial_guesses
            if previous_solution is None
            else (previous_solution,)
        )
        best_result = None
        for guess in guesses:
            result = least_squares(
                _fit_residual,
                guess,
                args=(
                    frequency_hz,
                    measured_reflection,
                    measured_transmission,
                    cutoff_frequency_hz,
                    thickness_a_m,
                    thickness_b_m,
                    holder_length_m,
                    reference_impedance_ohm,
                    measurement_direction,
                ),
                bounds=bounds,
                x_scale="jac",
                max_nfev=200,
            )
            if (
                np.all(np.isfinite(result.x))
                and (best_result is None or result.cost < best_result.cost)
            ):
                best_result = result

        if best_result is None or not best_result.success:
            raise RuntimeError(
                f"Two-layer permittivity fit failed at {frequency_hz / 1e9:.6g} GHz."
            )

        epsilon_a = complex(best_result.x[0], best_result.x[1])
        epsilon_b = complex(best_result.x[2], best_result.x[3])
        results[index] = (epsilon_a, epsilon_b)
        previous_solution = best_result.x

    if not np.any(np.isfinite(results.real)):
        raise RuntimeError(
            "No valid frequency points are above the configured waveguide cutoff."
        )

    return results
