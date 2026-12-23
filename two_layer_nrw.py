import numpy as np
from scipy.constants import c, mu_0
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix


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
    forward, reverse = retrieve_two_layer_permittivity_directions(
        frequencies_hz,
        s11_values,
        s21_values,
        s12_values,
        s22_values,
        cutoff_frequency_hz,
        thickness_a_m,
        thickness_b_m,
        holder_length_m,
        reference_impedances_ohm,
    )
    return (forward + reverse) / 2


def retrieve_two_layer_permittivity_directions(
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
    """Retrieve layer permittivities separately from each direction."""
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
    return forward, reverse


def retrieve_two_layer_properties_bidirectional(
    frequencies_hz,
    s11_values,
    s21_values,
    s12_values,
    s22_values,
    cutoff_frequency_hz,
    combined_thickness_m,
    holder_length_m,
    reference_impedances_ohm=50.0,
):
    """Estimate shared thicknesses, then retrieve permittivity in both directions."""
    frequencies_hz = np.asarray(frequencies_hz, dtype=float)
    s11_values = np.asarray(s11_values, dtype=complex)
    s21_values = np.asarray(s21_values, dtype=complex)
    s12_values = np.asarray(s12_values, dtype=complex)
    s22_values = np.asarray(s22_values, dtype=complex)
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
        or any(
            values.shape != frequencies_hz.shape
            for values in (
                s11_values,
                s21_values,
                s12_values,
                s22_values,
                reference_impedances_ohm,
            )
        )
    ):
        raise ValueError(
            "Frequency, S-parameter, and reference impedance arrays must match."
        )
    if not np.isfinite(cutoff_frequency_hz) or cutoff_frequency_hz <= 0:
        raise ValueError("Waveguide cutoff frequency must be greater than zero.")
    if not np.isfinite(combined_thickness_m) or combined_thickness_m <= 2e-6:
        raise ValueError(
            "Combined material thickness must exceed 0.002 mm for two layers."
        )
    if not np.isfinite(holder_length_m) or holder_length_m <= 0:
        raise ValueError("Sample-holder length must be greater than zero.")
    if combined_thickness_m > holder_length_m:
        raise ValueError(
            "Combined material thickness cannot exceed the sample-holder length."
        )
    if (
        not np.all(np.isfinite(reference_impedances_ohm))
        or np.any(reference_impedances_ohm <= 0)
    ):
        raise ValueError("S-parameter reference impedances must be finite and positive.")

    valid = (
        np.isfinite(frequencies_hz)
        & (frequencies_hz > cutoff_frequency_hz)
        & np.isfinite(s11_values)
        & np.isfinite(s21_values)
        & np.isfinite(s12_values)
        & np.isfinite(s22_values)
        & np.isfinite(reference_impedances_ohm)
    )
    valid_indices = np.flatnonzero(valid)
    if not valid_indices.size:
        raise RuntimeError(
            "No valid frequency points are above the configured waveguide cutoff."
        )

    fit_frequencies = frequencies_hz[valid]
    fit_s11 = s11_values[valid]
    fit_s21 = (s21_values[valid] + s12_values[valid]) / 2
    fit_s22 = s22_values[valid]
    fit_impedances = reference_impedances_ohm[valid]
    initial_permittivities = retrieve_two_layer_permittivity_bidirectional(
        fit_frequencies,
        fit_s11,
        fit_s21,
        fit_s21,
        fit_s22,
        cutoff_frequency_hz,
        combined_thickness_m / 2,
        combined_thickness_m / 2,
        holder_length_m,
        fit_impedances,
    )
    if not np.all(np.isfinite(initial_permittivities)):
        raise RuntimeError(
            "Could not initialize the joint thickness and permittivity fit."
        )

    min_fraction = 1e-6 / combined_thickness_m
    lower_bounds = (
        min_fraction,
        1e-3,
        -200.0,
        1e-3,
        -200.0,
    )
    upper_bounds = (
        1 - min_fraction,
        200.0,
        0.0,
        200.0,
        0.0,
    )
    thickness_estimates = []
    for index, (epsilon_a, epsilon_b) in enumerate(initial_permittivities):
        fit = least_squares(
            _single_frequency_joint_fit_residual,
            (
                0.5,
                epsilon_a.real,
                epsilon_a.imag,
                epsilon_b.real,
                epsilon_b.imag,
            ),
            bounds=(lower_bounds, upper_bounds),
            args=(
                fit_frequencies[index],
                fit_s11[index],
                fit_s21[index],
                fit_s22[index],
                cutoff_frequency_hz,
                combined_thickness_m,
                holder_length_m,
                fit_impedances[index],
            ),
            x_scale="jac",
            max_nfev=200,
        )
        if fit.success and np.all(np.isfinite(fit.x)):
            thickness_estimates.append(fit.x[0] * combined_thickness_m)

    required_estimates = max(3, int(np.ceil(fit_frequencies.size / 2)))
    if len(thickness_estimates) < required_estimates:
        raise RuntimeError(
            f"Layer thickness fitting succeeded at {len(thickness_estimates)} of "
            f"{fit_frequencies.size} frequencies; at least {required_estimates} "
            "are required. Check the S2P data, combined thickness, and holder length."
        )

    thickness_a_m = float(np.median(thickness_estimates))
    thickness_b_m = combined_thickness_m - thickness_a_m
    forward, reverse = retrieve_two_layer_permittivity_directions(
        frequencies_hz,
        s11_values,
        s21_values,
        s12_values,
        s22_values,
        cutoff_frequency_hz,
        thickness_a_m,
        thickness_b_m,
        holder_length_m,
        reference_impedances_ohm,
    )
    return thickness_a_m, thickness_b_m, forward, reverse


def retrieve_two_layer_properties_auto_thickness_bidirectional(
    frequencies_hz,
    s11_values,
    s21_values,
    s12_values,
    s22_values,
    cutoff_frequency_hz,
    holder_length_m,
    reference_impedances_ohm=50.0,
):
    """Estimate both layer thicknesses from broadband bidirectional S-parameters."""
    frequencies_hz = np.asarray(frequencies_hz, dtype=float)
    s11_values = np.asarray(s11_values, dtype=complex)
    s21_values = np.asarray(s21_values, dtype=complex)
    s12_values = np.asarray(s12_values, dtype=complex)
    s22_values = np.asarray(s22_values, dtype=complex)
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
        or any(
            values.shape != frequencies_hz.shape
            for values in (
                s11_values,
                s21_values,
                s12_values,
                s22_values,
                reference_impedances_ohm,
            )
        )
    ):
        raise ValueError(
            "Frequency, S-parameter, and reference impedance arrays must match."
        )
    if not np.isfinite(cutoff_frequency_hz) or cutoff_frequency_hz <= 0:
        raise ValueError("Waveguide cutoff frequency must be greater than zero.")
    if not np.isfinite(holder_length_m) or holder_length_m <= 0:
        raise ValueError("Sample-holder length must be greater than zero.")
    if (
        not np.all(np.isfinite(reference_impedances_ohm))
        or np.any(reference_impedances_ohm <= 0)
    ):
        raise ValueError("S-parameter reference impedances must be finite and positive.")

    valid = (
        np.isfinite(frequencies_hz)
        & (frequencies_hz > cutoff_frequency_hz)
        & np.isfinite(s11_values)
        & np.isfinite(s21_values)
        & np.isfinite(s12_values)
        & np.isfinite(s22_values)
        & np.isfinite(reference_impedances_ohm)
    )
    valid_indices = np.flatnonzero(valid)
    if valid_indices.size < 3:
        raise RuntimeError(
            "At least three valid frequency points above cutoff are required "
            "to estimate unknown thicknesses."
        )

    fit_point_count = min(51, valid_indices.size)
    fit_indices = valid_indices[
        np.linspace(
            0,
            valid_indices.size - 1,
            fit_point_count,
            dtype=int,
        )
    ]
    fit_frequencies = frequencies_hz[fit_indices]
    fit_s11 = s11_values[fit_indices]
    fit_s21 = (
        s21_values[fit_indices] + s12_values[fit_indices]
    ) / 2
    fit_s22 = s22_values[fit_indices]
    fit_impedances = reference_impedances_ohm[fit_indices]
    fit_count = len(fit_frequencies)
    data_residual_count = 6 * fit_count
    smoothness_residual_count = 4 * (fit_count - 2)
    residual_count = data_residual_count + smoothness_residual_count
    parameter_count = 2 + 4 * fit_count
    smoothness_weight = 0.05
    jacobian_sparsity = lil_matrix(
        (residual_count, parameter_count),
        dtype=np.int8,
    )
    for index in range(fit_count):
        residual_slice = slice(6 * index, 6 * index + 6)
        parameter_slice = slice(2 + 4 * index, 6 + 4 * index)
        jacobian_sparsity[residual_slice, :2] = 1
        jacobian_sparsity[residual_slice, parameter_slice] = 1
    for index in range(fit_count - 2):
        for component in range(4):
            row = data_residual_count + 4 * index + component
            jacobian_sparsity[
                row,
                2 + 4 * index + component,
            ] = 1
            jacobian_sparsity[
                row,
                2 + 4 * (index + 1) + component,
            ] = 1
            jacobian_sparsity[
                row,
                2 + 4 * (index + 2) + component,
            ] = 1
    jacobian_sparsity = jacobian_sparsity.tocsr()

    def residual(parameters):
        total_fraction, split_fraction = parameters[:2]
        thickness_a_m = (
            total_fraction * split_fraction * holder_length_m
        )
        thickness_b_m = (
            total_fraction * (1 - split_fraction) * holder_length_m
        )
        values = np.empty(residual_count)
        for index, frequency_hz in enumerate(fit_frequencies):
            epsilon_parameters = parameters[2 + 4 * index:6 + 4 * index]
            calculated = _calculate_stack_sparameters(
                frequency_hz,
                complex(epsilon_parameters[0], epsilon_parameters[1]),
                complex(epsilon_parameters[2], epsilon_parameters[3]),
                cutoff_frequency_hz,
                thickness_a_m,
                thickness_b_m,
                holder_length_m,
                fit_impedances[index],
            )
            differences = np.array(
                (
                    calculated[0] - fit_s11[index],
                    calculated[1] - fit_s21[index],
                    calculated[3] - fit_s22[index],
                )
            )
            values[6 * index:6 * index + 6] = np.column_stack(
                (differences.real, differences.imag)
            ).ravel()
        permittivity_parameters = parameters[2:].reshape(fit_count, 4)
        values[data_residual_count:] = (
            smoothness_weight
            * np.diff(permittivity_parameters, n=2, axis=0).ravel()
        )
        return values

    lower_bounds = np.r_[
        2e-6 / holder_length_m,
        1e-4,
        np.tile((1e-3, -200.0, 1e-3, -200.0), fit_count),
    ]
    upper_bounds = np.r_[
        1 - 2e-6 / holder_length_m,
        1 - 1e-4,
        np.tile((200.0, 0.0, 200.0, 0.0), fit_count),
    ]
    fit_results = []
    initialization_errors = []
    for total_fraction, split_fraction in (
        (0.5, 0.5),
        (0.2, 0.8),
        (0.8, 0.5),
    ):
        initial_thickness_a_m = (
            total_fraction * split_fraction * holder_length_m
        )
        initial_thickness_b_m = (
            total_fraction * (1 - split_fraction) * holder_length_m
        )
        try:
            initial_permittivities = retrieve_two_layer_permittivity_bidirectional(
                fit_frequencies,
                fit_s11,
                fit_s21,
                fit_s21,
                fit_s22,
                cutoff_frequency_hz,
                initial_thickness_a_m,
                initial_thickness_b_m,
                holder_length_m,
                fit_impedances,
            )
        except (RuntimeError, ValueError) as error:
            initialization_errors.append(str(error))
            continue
        if not np.all(np.isfinite(initial_permittivities)):
            initialization_errors.append(
                "Initial permittivity retrieval returned non-finite values."
            )
            continue

        initial_parameters = np.r_[
            total_fraction,
            split_fraction,
            np.column_stack(
                (
                    initial_permittivities[:, 0].real,
                    initial_permittivities[:, 0].imag,
                    initial_permittivities[:, 1].real,
                    initial_permittivities[:, 1].imag,
                )
            ).ravel(),
        ]
        initial_parameters = np.minimum(
            np.maximum(initial_parameters, lower_bounds + 1e-9),
            upper_bounds - 1e-9,
        )
        fit = least_squares(
            residual,
            initial_parameters,
            bounds=(lower_bounds, upper_bounds),
            jac_sparsity=jacobian_sparsity,
            x_scale="jac",
            max_nfev=300,
            ftol=1e-6,
            xtol=1e-6,
            gtol=1e-6,
        )
        if not fit.success:
            retry = least_squares(
                residual,
                fit.x,
                bounds=(lower_bounds, upper_bounds),
                jac_sparsity=jacobian_sparsity,
                x_scale="jac",
                max_nfev=100,
                ftol=1e-5,
                xtol=1e-5,
                gtol=1e-5,
            )
            if retry.success or retry.cost < fit.cost:
                fit = retry
        if np.all(np.isfinite(fit.x)) and np.isfinite(fit.cost):
            fit_results.append(fit)

    converged_results = [
        result
        for result in fit_results
        if result.success
    ]
    if not converged_results:
        details = (
            f" {initialization_errors[0]}"
            if initialization_errors
            else ""
        )
        raise RuntimeError(
            "Automatic thickness estimation did not converge."
            f"{details} Enter a known combined material thickness and retry."
        )

    converged_results.sort(key=lambda result: result.cost)
    fit_results.sort(key=lambda result: result.cost)
    best_fit = converged_results[0]
    if fit_results[0].cost < best_fit.cost * 0.9:
        raise RuntimeError(
            "Automatic thickness estimation did not converge to the best "
            "available fit. Enter a known combined material thickness and retry."
        )
    best_rms_error = np.sqrt(
        2 * np.sum(best_fit.fun[:data_residual_count] ** 2)
        / data_residual_count
    )
    if best_rms_error > 0.05:
        raise RuntimeError(
            "Automatic thickness estimation could not fit the measured "
            "S-parameters reliably. Check the sample-holder length, layer "
            "order, and measurement, or enter a known combined thickness."
        )

    best_thickness_a_m = (
        best_fit.x[0] * best_fit.x[1] * holder_length_m
    )
    best_thickness_b_m = (
        best_fit.x[0] * (1 - best_fit.x[1]) * holder_length_m
    )
    fitted_permittivities = best_fit.x[2:].reshape(fit_count, 4)
    epsilon_a = (
        fitted_permittivities[:, 0]
        + 1j * fitted_permittivities[:, 1]
    )
    epsilon_b = (
        fitted_permittivities[:, 2]
        + 1j * fitted_permittivities[:, 3]
    )
    dielectric_difference = np.median(np.abs(epsilon_a - epsilon_b))
    dielectric_scale = max(
        float(np.median(np.abs(np.concatenate((epsilon_a, epsilon_b))))),
        1.0,
    )
    if dielectric_difference <= 0.01 * dielectric_scale:
        raise RuntimeError(
            "The two layers have indistinguishable dielectric responses in "
            "this measurement, so their individual thicknesses cannot be "
            "separated reliably."
        )

    normalized_frequency = (
        fit_frequencies - fit_frequencies[0]
    ) / (fit_frequencies[-1] - fit_frequencies[0])
    single_layer_basis = np.column_stack(
        (
            (1 - normalized_frequency) ** 2,
            2 * (1 - normalized_frequency) * normalized_frequency,
            normalized_frequency**2,
        )
    )
    effective_permittivity = (epsilon_a + epsilon_b) / 2
    single_layer_controls = np.linalg.lstsq(
        single_layer_basis,
        np.column_stack(
            (effective_permittivity.real, effective_permittivity.imag)
        ),
        rcond=None,
    )[0]
    single_layer_lower_bounds = np.r_[
        2e-6 / holder_length_m,
        np.tile((1e-3, -200.0), 3),
    ]
    single_layer_upper_bounds = np.r_[
        1 - 2e-6 / holder_length_m,
        np.tile((200.0, 0.0), 3),
    ]

    def single_layer_residual(parameters):
        total_thickness_m = parameters[0] * holder_length_m
        epsilon_values = (
            single_layer_basis @ parameters[1:].reshape(3, 2)
        )
        values = np.empty(data_residual_count)
        for index, frequency_hz in enumerate(fit_frequencies):
            calculated = _calculate_stack_sparameters(
                frequency_hz,
                complex(epsilon_values[index, 0], epsilon_values[index, 1]),
                1.0 + 0j,
                cutoff_frequency_hz,
                total_thickness_m,
                0.0,
                holder_length_m,
                fit_impedances[index],
            )
            differences = np.array(
                (
                    calculated[0] - fit_s11[index],
                    calculated[1] - fit_s21[index],
                    calculated[3] - fit_s22[index],
                )
            )
            values[6 * index:6 * index + 6] = np.column_stack(
                (differences.real, differences.imag)
            ).ravel()
        return values

    single_layer_fits = []
    for total_fraction in (
        best_fit.x[0],
        0.5,
        0.8,
    ):
        initial_parameters = np.r_[
            total_fraction,
            single_layer_controls.ravel(),
        ]
        initial_parameters = np.minimum(
            np.maximum(
                initial_parameters,
                single_layer_lower_bounds + 1e-9,
            ),
            single_layer_upper_bounds - 1e-9,
        )
        fit = least_squares(
            single_layer_residual,
            initial_parameters,
            bounds=(
                single_layer_lower_bounds,
                single_layer_upper_bounds,
            ),
            x_scale="jac",
            max_nfev=300,
            ftol=1e-6,
            xtol=1e-6,
            gtol=1e-6,
        )
        if fit.success and np.isfinite(fit.cost):
            single_layer_fits.append(fit)
    if not single_layer_fits:
        raise RuntimeError(
            "Could not validate the automatic thickness fit against a "
            "single-layer response. Check the S-parameter capture and retry."
        )
    single_layer_rms_error = np.sqrt(
        2 * min(fit.cost for fit in single_layer_fits)
        / data_residual_count
    )
    if single_layer_rms_error <= max(best_rms_error * 5, 5e-5):
        raise RuntimeError(
            "The measurement does not clearly distinguish the Sample A/B "
            "interface from one continuous material layer. The combined "
            "thickness may be estimable, but the individual layer thicknesses "
            "are not reliable from this capture."
        )

    indistinguishable_score = best_fit.cost * 1.1 + 1e-12
    indistinguishable_fits = [
        result
        for result in fit_results
        if result.cost <= indistinguishable_score
    ]
    for fit in indistinguishable_fits[1:]:
        thickness_a_m = fit.x[0] * fit.x[1] * holder_length_m
        thickness_b_m = fit.x[0] * (1 - fit.x[1]) * holder_length_m
        if (
            abs(thickness_a_m - best_thickness_a_m) > 0.1e-3
            or abs(thickness_b_m - best_thickness_b_m) > 0.1e-3
        ):
            raise RuntimeError(
                "The measured S-parameters allow multiple similarly good "
                "thickness solutions, so the individual layer thicknesses "
                "cannot be determined reliably. Enter a known combined "
                "material thickness or provide a more informative measurement."
            )
    if min(best_thickness_a_m, best_thickness_b_m) <= 1e-6:
        raise RuntimeError(
            "Automatic thickness estimation placed one layer below 0.001 mm. "
            "The two layers may not be distinguishable in this measurement."
        )

    forward, reverse = retrieve_two_layer_permittivity_directions(
        frequencies_hz,
        s11_values,
        s21_values,
        s12_values,
        s22_values,
        cutoff_frequency_hz,
        best_thickness_a_m,
        best_thickness_b_m,
        holder_length_m,
        reference_impedances_ohm,
    )
    return best_thickness_a_m, best_thickness_b_m, forward, reverse


def _single_frequency_joint_fit_residual(
    parameters,
    frequency_hz,
    s11_value,
    s21_value,
    s22_value,
    cutoff_frequency_hz,
    combined_thickness_m,
    holder_length_m,
    reference_impedance_ohm,
):
    thickness_a_m = parameters[0] * combined_thickness_m
    thickness_b_m = combined_thickness_m - thickness_a_m
    epsilon_a = complex(parameters[1], parameters[2])
    epsilon_b = complex(parameters[3], parameters[4])
    calculated_s11, calculated_s21, _, calculated_s22 = (
        _calculate_stack_sparameters(
            frequency_hz,
            epsilon_a,
            epsilon_b,
            cutoff_frequency_hz,
            thickness_a_m,
            thickness_b_m,
            holder_length_m,
            reference_impedance_ohm,
        )
    )
    differences = np.array(
        (
            calculated_s11 - s11_value,
            calculated_s21 - s21_value,
            calculated_s22 - s22_value,
        )
    )
    return np.column_stack((differences.real, differences.imag)).ravel()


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


def estimate_two_layer_thicknesses_staged(
    frequencies_hz,
    s11_values,
    s21_values,
    s12_values,
    s22_values,
    cutoff_frequency_hz,
    holder_length_m,
    reference_impedances_ohm=50.0,
):
    """Estimate staged thicknesses with constant-permittivity directional fits."""
    frequencies_hz = np.asarray(frequencies_hz, dtype=float)
    s11_values = np.asarray(s11_values, dtype=complex)
    s21_values = np.asarray(s21_values, dtype=complex)
    s12_values = np.asarray(s12_values, dtype=complex)
    s22_values = np.asarray(s22_values, dtype=complex)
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
        or any(
            values.shape != frequencies_hz.shape
            for values in (
                s11_values,
                s21_values,
                s12_values,
                s22_values,
                reference_impedances_ohm,
            )
        )
    ):
        raise ValueError(
            "Frequency, S-parameter, and reference impedance arrays must match."
        )
    if not np.isfinite(cutoff_frequency_hz) or cutoff_frequency_hz <= 0:
        raise ValueError("Waveguide cutoff frequency must be greater than zero.")
    if not np.isfinite(holder_length_m) or holder_length_m <= 0:
        raise ValueError("Sample-holder length must be greater than zero.")
    if (
        not np.all(np.isfinite(reference_impedances_ohm))
        or np.any(reference_impedances_ohm <= 0)
    ):
        raise ValueError(
            "S-parameter reference impedances must be finite and positive."
        )

    valid = (
        np.isfinite(frequencies_hz)
        & (frequencies_hz > cutoff_frequency_hz)
        & np.isfinite(s11_values)
        & np.isfinite(s21_values)
        & np.isfinite(s12_values)
        & np.isfinite(s22_values)
        & np.isfinite(reference_impedances_ohm)
    )
    valid_indices = np.flatnonzero(valid)
    if valid_indices.size < 3:
        raise RuntimeError(
            "At least three valid frequency points above cutoff are required "
            "for the staged thickness estimate."
        )

    fit_indices = valid_indices[
        np.linspace(
            0,
            valid_indices.size - 1,
            min(51, valid_indices.size),
            dtype=int,
        )
    ]
    fit_frequencies = frequencies_hz[fit_indices]
    fit_s11 = s11_values[fit_indices]
    fit_s21 = s21_values[fit_indices]
    fit_s12 = s12_values[fit_indices]
    fit_s22 = s22_values[fit_indices]
    fit_impedances = reference_impedances_ohm[fit_indices]

    def residual(parameters, direction):
        total_thickness_m = parameters[0] * holder_length_m
        thickness_a_m = total_thickness_m * parameters[1]
        thickness_b_m = total_thickness_m - thickness_a_m
        epsilon_a = complex(parameters[2], parameters[3])
        epsilon_b = complex(parameters[4], parameters[5])
        values = []
        for index, frequency_hz in enumerate(fit_frequencies):
            calculated = _calculate_stack_sparameters(
                frequency_hz,
                epsilon_a,
                epsilon_b,
                cutoff_frequency_hz,
                thickness_a_m,
                thickness_b_m,
                holder_length_m,
                fit_impedances[index],
            )
            comparisons = []
            if direction in ("forward", "bidirectional"):
                comparisons.extend(
                    (
                        calculated[0] - fit_s11[index],
                        calculated[1] - fit_s21[index],
                    )
                )
            if direction in ("reverse", "bidirectional"):
                comparisons.extend(
                    (
                        calculated[3] - fit_s22[index],
                        calculated[2] - fit_s12[index],
                    )
                )
            for difference in comparisons:
                values.extend((difference.real, difference.imag))
        return np.asarray(values)

    lower_bounds = np.array(
        (
            2e-6 / holder_length_m,
            1e-4,
            1e-3,
            -200.0,
            1e-3,
            -200.0,
        )
    )
    upper_bounds = np.array((1 - 2e-6 / holder_length_m, 1 - 1e-4, 200, 0, 200, 0))
    initial_parameters = (0.5, 0.5, 2.5, -0.02, 4.2, -0.08)

    def fit_direction(direction, starts, retry_with_initial=True):
        fits = []
        for start in starts:
            start = np.minimum(
                np.maximum(
                    np.asarray(start, dtype=float),
                    lower_bounds + 1e-9,
                ),
                upper_bounds - 1e-9,
            )
            fit = least_squares(
                residual,
                start,
                args=(direction,),
                bounds=(lower_bounds, upper_bounds),
                x_scale="jac",
                max_nfev=1000,
                ftol=1e-6,
                xtol=1e-6,
                gtol=1e-6,
            )
            if fit.success and np.all(np.isfinite(fit.x)) and np.isfinite(fit.cost):
                fits.append(fit)
                if direction != "bidirectional":
                    return fit
        if not fits:
            if retry_with_initial and any(
                not np.array_equal(start, initial_parameters)
                for start in starts
            ):
                return fit_direction(
                    direction,
                    (initial_parameters,),
                    retry_with_initial=False,
                )
            raise RuntimeError(
                f"The staged {direction} thickness fit did not converge."
            )
        return min(fits, key=lambda fit: fit.cost)

    reverse_fit = fit_direction("reverse", (initial_parameters,))
    forward_fit = fit_direction("forward", (reverse_fit.x,))
    bidirectional_fit = fit_direction(
        "bidirectional",
        starts=(
            forward_fit.x,
            reverse_fit.x,
        ),
    )

    def thickness_pair(fit):
        total_thickness_m = fit.x[0] * holder_length_m
        thickness_a_m = total_thickness_m * fit.x[1]
        thickness_b_m = total_thickness_m - thickness_a_m
        return float(thickness_a_m), float(thickness_b_m)

    def permittivity_pair(fit):
        epsilon_a = complex(fit.x[2], fit.x[3])
        epsilon_b = complex(fit.x[4], fit.x[5])
        return epsilon_a, epsilon_b

    return {
        "forward": thickness_pair(forward_fit),
        "reverse": thickness_pair(reverse_fit),
        "bidirectional": thickness_pair(bidirectional_fit),
        "forward_permittivity": permittivity_pair(forward_fit),
        "reverse_permittivity": permittivity_pair(reverse_fit),
        "bidirectional_permittivity": permittivity_pair(bidirectional_fit),
        "rms_error": float(np.sqrt(2 * np.mean(bidirectional_fit.fun**2))),
    }
