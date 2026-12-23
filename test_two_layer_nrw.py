import unittest

import numpy as np
import skrf as rf

from two_layer_nrw import (
    _retrieve_two_layer_permittivity,
    retrieve_two_layer_permittivity,
    retrieve_two_layer_permittivity_bidirectional,
    retrieve_two_layer_properties_bidirectional,
    retrieve_two_layer_properties_auto_thickness_bidirectional,
    estimate_two_layer_thicknesses_staged,
)


class TwoLayerNrwTests(unittest.TestCase):
    def test_recovers_both_permittivities_from_stacked_s_parameters(self):
        frequencies_hz = np.linspace(8.2e9, 12.4e9, 31)
        cutoff_frequency_hz = 6.557e9
        thickness_a_m = 2e-3
        thickness_b_m = 3e-3
        holder_length_m = 9.44e-3
        epsilon_a = 2.5 - 0.02j
        epsilon_b = 4.2 - 0.08j
        frequency = rf.Frequency.from_f(frequencies_hz, unit="hz")
        waveguide = rf.instances.RectangularWaveguide
        layer_a = waveguide(frequency, a=0.02286, ep_r=epsilon_a, mu_r=1)
        layer_b = waveguide(frequency, a=0.02286, ep_r=epsilon_b, mu_r=1)
        air = waveguide(frequency, a=0.02286, ep_r=1, mu_r=1)
        measurement = (
            layer_a.line(thickness_a_m, unit="m")
            ** layer_b.line(thickness_b_m, unit="m")
            ** air.line(holder_length_m - thickness_a_m - thickness_b_m, unit="m")
        )
        measurement.renormalize(50)

        recovered = retrieve_two_layer_permittivity(
            frequencies_hz,
            measurement.s[:, 0, 0],
            measurement.s[:, 1, 0],
            cutoff_frequency_hz,
            thickness_a_m,
            thickness_b_m,
            holder_length_m,
            measurement.z0[:, 0].real,
        )

        np.testing.assert_allclose(recovered[:, 0], epsilon_a, atol=0.02)
        np.testing.assert_allclose(recovered[:, 1], epsilon_b, atol=0.02)
        reverse = _retrieve_two_layer_permittivity(
            frequencies_hz,
            measurement.s[:, 1, 1],
            measurement.s[:, 0, 1],
            cutoff_frequency_hz,
            thickness_a_m,
            thickness_b_m,
            holder_length_m,
            measurement.z0[:, 0].real,
            "reverse",
        )
        np.testing.assert_allclose(reverse[:, 0], epsilon_a, atol=0.02)
        np.testing.assert_allclose(reverse[:, 1], epsilon_b, atol=0.02)

    def test_averages_permittivity_retrieved_from_both_ports(self):
        frequencies_hz = np.linspace(8.2e9, 12.4e9, 31)
        cutoff_frequency_hz = 6.557e9
        thickness_a_m = 2e-3
        thickness_b_m = 3e-3
        holder_length_m = 9.44e-3
        epsilon_a = 2.5 - 0.02j
        epsilon_b = 4.2 - 0.08j
        frequency = rf.Frequency.from_f(frequencies_hz, unit="hz")
        waveguide = rf.instances.RectangularWaveguide
        layer_a = waveguide(frequency, a=0.02286, ep_r=epsilon_a, mu_r=1)
        layer_b = waveguide(frequency, a=0.02286, ep_r=epsilon_b, mu_r=1)
        air = waveguide(frequency, a=0.02286, ep_r=1, mu_r=1)
        measurement = (
            layer_a.line(thickness_a_m, unit="m")
            ** layer_b.line(thickness_b_m, unit="m")
            ** air.line(holder_length_m - thickness_a_m - thickness_b_m, unit="m")
        )
        measurement.renormalize(50)

        recovered = retrieve_two_layer_permittivity_bidirectional(
            frequencies_hz,
            measurement.s[:, 0, 0],
            measurement.s[:, 1, 0],
            measurement.s[:, 0, 1],
            measurement.s[:, 1, 1],
            cutoff_frequency_hz,
            thickness_a_m,
            thickness_b_m,
            holder_length_m,
            measurement.z0[:, 0].real,
        )

        np.testing.assert_allclose(recovered[:, 0], epsilon_a, atol=0.02)
        np.testing.assert_allclose(recovered[:, 1], epsilon_b, atol=0.02)

    def test_recovers_shared_layer_thicknesses_and_permittivities(self):
        frequencies_hz = np.linspace(8.2e9, 12.4e9, 21)
        cutoff_frequency_hz = 6.557e9
        thickness_a_m = 2e-3
        thickness_b_m = 3e-3
        combined_thickness_m = thickness_a_m + thickness_b_m
        holder_length_m = 9.44e-3
        epsilon_a = np.linspace(2.4 - 0.02j, 2.7 - 0.03j, len(frequencies_hz))
        epsilon_b = np.linspace(4.0 - 0.06j, 4.4 - 0.1j, len(frequencies_hz))
        frequency = rf.Frequency.from_f(frequencies_hz, unit="hz")
        waveguide = rf.instances.RectangularWaveguide
        layer_a = waveguide(frequency, a=0.02286, ep_r=epsilon_a, mu_r=1)
        layer_b = waveguide(frequency, a=0.02286, ep_r=epsilon_b, mu_r=1)
        air = waveguide(frequency, a=0.02286, ep_r=1, mu_r=1)
        measurement = (
            layer_a.line(thickness_a_m, unit="m")
            ** layer_b.line(thickness_b_m, unit="m")
            ** air.line(holder_length_m - combined_thickness_m, unit="m")
        )
        measurement.renormalize(50)

        recovered_a_m, recovered_b_m, forward, reverse = (
            retrieve_two_layer_properties_bidirectional(
                frequencies_hz,
                measurement.s[:, 0, 0],
                measurement.s[:, 1, 0],
                measurement.s[:, 0, 1],
                measurement.s[:, 1, 1],
                cutoff_frequency_hz,
                combined_thickness_m,
                holder_length_m,
                measurement.z0[:, 0].real,
            )
        )

        self.assertAlmostEqual(recovered_a_m, thickness_a_m, delta=0.1e-3)
        self.assertAlmostEqual(recovered_b_m, thickness_b_m, delta=0.1e-3)
        np.testing.assert_allclose(forward[:, 0], epsilon_a, atol=0.03)
        np.testing.assert_allclose(forward[:, 1], epsilon_b, atol=0.03)
        np.testing.assert_allclose(reverse[:, 0], epsilon_a, atol=0.03)
        np.testing.assert_allclose(reverse[:, 1], epsilon_b, atol=0.03)

    def test_estimates_unknown_layer_thicknesses_from_bidirectional_data(self):
        frequencies_hz = np.linspace(8.2e9, 12.4e9, 61)
        cutoff_frequency_hz = 6.557e9
        thickness_a_m = 2e-3
        thickness_b_m = 3e-3
        holder_length_m = 9.44e-3
        epsilon_a = np.linspace(2.4 - 0.02j, 2.7 - 0.03j, len(frequencies_hz))
        epsilon_b = np.linspace(4.0 - 0.06j, 4.4 - 0.1j, len(frequencies_hz))
        frequency = rf.Frequency.from_f(frequencies_hz, unit="hz")
        waveguide = rf.instances.RectangularWaveguide
        layer_a = waveguide(frequency, a=0.02286, ep_r=epsilon_a, mu_r=1)
        layer_b = waveguide(frequency, a=0.02286, ep_r=epsilon_b, mu_r=1)
        air = waveguide(frequency, a=0.02286, ep_r=1, mu_r=1)
        measurement = (
            layer_a.line(thickness_a_m, unit="m")
            ** layer_b.line(thickness_b_m, unit="m")
            ** air.line(
                holder_length_m - thickness_a_m - thickness_b_m,
                unit="m",
            )
        )
        measurement.renormalize(50)
        noise = np.random.default_rng(42).normal(
            size=measurement.s.shape,
        ) + 1j * np.random.default_rng(43).normal(
            size=measurement.s.shape,
        )
        measured_s = measurement.s + noise * 1e-4

        recovered_a_m, recovered_b_m, forward, reverse = (
            retrieve_two_layer_properties_auto_thickness_bidirectional(
                frequencies_hz,
                measured_s[:, 0, 0],
                measured_s[:, 1, 0],
                measured_s[:, 0, 1],
                measured_s[:, 1, 1],
                cutoff_frequency_hz,
                holder_length_m,
                measurement.z0[:, 0].real,
            )
        )

        self.assertAlmostEqual(recovered_a_m, thickness_a_m, delta=0.1e-3)
        self.assertAlmostEqual(recovered_b_m, thickness_b_m, delta=0.1e-3)
        self.assertTrue(np.all(np.isfinite(forward.real)))
        self.assertTrue(np.all(np.isfinite(reverse.real)))

    def test_staged_fit_uses_both_directions(self):
        frequencies_hz = np.linspace(8.2e9, 12.4e9, 31)
        cutoff_frequency_hz = 6.557e9
        thickness_a_m = 2e-3
        thickness_b_m = 3e-3
        holder_length_m = 9.44e-3
        frequency = rf.Frequency.from_f(frequencies_hz, unit="hz")
        waveguide = rf.instances.RectangularWaveguide
        layer_a = waveguide(
            frequency,
            a=0.02286,
            ep_r=2.5 - 0.02j,
            mu_r=1,
        )
        layer_b = waveguide(
            frequency,
            a=0.02286,
            ep_r=4.2 - 0.08j,
            mu_r=1,
        )
        air = waveguide(frequency, a=0.02286, ep_r=1, mu_r=1)
        measurement = (
            layer_a.line(thickness_a_m, unit="m")
            ** layer_b.line(thickness_b_m, unit="m")
            ** air.line(
                holder_length_m - thickness_a_m - thickness_b_m,
                unit="m",
            )
        )
        measurement.renormalize(50)

        estimates = estimate_two_layer_thicknesses_staged(
            frequencies_hz,
            measurement.s[:, 0, 0],
            measurement.s[:, 1, 0],
            measurement.s[:, 0, 1],
            measurement.s[:, 1, 1],
            cutoff_frequency_hz,
            holder_length_m,
            measurement.z0[:, 0].real,
        )

        self.assertAlmostEqual(
            estimates["forward"][0],
            thickness_a_m,
            delta=0.1e-3,
        )
        self.assertAlmostEqual(
            estimates["reverse"][1],
            thickness_b_m,
            delta=0.1e-3,
        )
        self.assertAlmostEqual(
            estimates["bidirectional"][0],
            thickness_a_m,
            delta=0.1e-3,
        )
        self.assertAlmostEqual(
            estimates["bidirectional"][1],
            thickness_b_m,
            delta=0.1e-3,
        )
        np.testing.assert_allclose(
            estimates["bidirectional_permittivity"],
            (2.5 - 0.02j, 4.2 - 0.08j),
            atol=0.02,
        )

    def test_rejects_individual_thicknesses_when_layers_are_indistinguishable(self):
        frequencies_hz = np.linspace(8.2e9, 12.4e9, 25)
        cutoff_frequency_hz = 6.557e9
        holder_length_m = 9.44e-3
        frequency = rf.Frequency.from_f(frequencies_hz, unit="hz")
        waveguide = rf.instances.RectangularWaveguide
        identical_layer = waveguide(
            frequency,
            a=0.02286,
            ep_r=3 - 0.05j,
            mu_r=1,
        )
        air = waveguide(frequency, a=0.02286, ep_r=1, mu_r=1)
        measurement = (
            identical_layer.line(2e-3, unit="m")
            ** identical_layer.line(3e-3, unit="m")
            ** air.line(holder_length_m - 5e-3, unit="m")
        )
        measurement.renormalize(50)

        with self.assertRaisesRegex(RuntimeError, "one continuous material layer"):
            retrieve_two_layer_properties_auto_thickness_bidirectional(
                frequencies_hz,
                measurement.s[:, 0, 0],
                measurement.s[:, 1, 0],
                measurement.s[:, 0, 1],
                measurement.s[:, 1, 1],
                cutoff_frequency_hz,
                holder_length_m,
                measurement.z0[:, 0].real,
            )

    def test_rejects_samples_that_exceed_holder_length(self):
        with self.assertRaisesRegex(ValueError, "cannot exceed"):
            retrieve_two_layer_permittivity(
                [10e9],
                [-0.2j],
                [0.8 - 0.1j],
                6.557e9,
                6e-3,
                5e-3,
                9e-3,
            )


if __name__ == "__main__":
    unittest.main()
