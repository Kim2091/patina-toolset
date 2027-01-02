"""A triangle with next to no height must not take all the room on the picture."""

import numpy as np

from patina.mesh import uv as UV
from patina.mesh.frozen import from_arrays


def test_a_sliver_is_laid_flat_true_to_size():
    P = np.array([[1.2462984323501587, -1.0350924730300903, 1.49494469165802], [1.2203446626663208, -1.0204373598098755, 1.5079063177108765], [1.2177263498306274, -1.0189589262008667, 1.5092140436172485],
                  [0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], np.float32)
    N = np.repeat([[-0.005678803194314241, 0.6568320989608765, -0.7540155053138733], [0, 0, 1]], [3, 4], 0).astype(np.float32)
    T = np.array([[0, 1, 2], [3, 4, 5], [3, 5, 6]])
    none = {"sharp_segments": np.zeros((0, 6), np.float32), "sharp_convex": np.zeros(0, np.uint32), "sharp_part": np.zeros(0, np.uint32), "sharp_normals": np.zeros((0, 6), np.float32)}
    mesh = from_arrays({"position": P, "normal": N, "triangles": T.astype(np.uint32), "tri_part": np.zeros(3, np.uint32), "tri_material": np.zeros(3, np.uint32), **none}, {"parts": ["a"], "materials": ["a"]})
    # what xatlas made of such a triangle in a large model
    uv = np.array([[0, 0], [197.6, 0], [0.01, 0], [5, 5], [6, 5], [6, 6], [5, 6]], float)
    xref, got, tri, chart = UV._true(mesh, np.arange(7), uv, T, np.array([1, 2, 2]))
    assert np.allclose(UV._edge_lengths(got, tri), UV._edge_lengths(P, T), atol=1e-6)
    assert sorted(chart) == [1, 1, 2] and (mesh.position[xref[tri]] == P[T]).all()
    same = UV._true(mesh, np.arange(7), got[[7, 8, 9, 3, 4, 5, 6]], T, np.array([1, 2, 2]))
    assert len(same[1]) == 7                                # what is true already stays
    ch = UV.compute_charts(mesh)
    assert UV._edge_lengths(ch.uv, ch.triangles).max() < 1.5


def test_pieces_far_from_the_origin_still_fit(monkeypatch):
    """Beside a sliver a kilometre long xatlas lays the others hundreds of metres off, where float32 knows a tenth of a millimetre: no size fitted any more, and a part got 15 mm for a pixel."""
    from patina.testing import mesh_samples

    mesh = mesh_samples.SAMPLES["beveled_box_pair"]()
    near, true = UV.pack(mesh, 1024).texel_density, UV._true
    monkeypatch.setattr(UV, "_true", lambda *a: (lambda xref, uv, tri, chart: (xref, uv + 900.0, tri, chart))(*true(*a)))
    ch = UV.compute_charts(mesh)
    assert np.abs(ch.uv).max() < 4 * np.ptp(mesh.position, axis=0).max()
    assert abs(UV.pack(mesh, 1024).texel_density / near - 1) < 0.02
