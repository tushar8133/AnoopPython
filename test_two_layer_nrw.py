import unittest

import numpy as np
import skrf as rf

from two_layer_nrw import (
    _retrieve_two_layer_permittivity,
    retrieve_two_layer_permittivity,
    retrieve_two_layer_permittivity_bidirectional,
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
