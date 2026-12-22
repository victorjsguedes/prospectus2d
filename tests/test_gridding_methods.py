from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import ezdxf
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import QuadMesh
from matplotlib.figure import Figure
from scipy.spatial.distance import cdist

from prospectus2d.dados import prepare
from prospectus2d.gridding import CURVATURE, KRIGING, estimated_grid, suggested_geometry
from prospectus2d.grafico import DEFAULTS, draw
from prospectus2d.projeto import Model, Project, read_project, save_project
from prospectus2d.exportacao import export_model


class GriddingTests(unittest.TestCase):
    def test_kriging_system_and_minimum_bending_plane(self):
        xy = np.array([[0,0],[4,0],[0,2],[4,2],[1,1]],dtype=float)
        z = np.array([-1., 3., 2., 0., 7.])
        x = np.linspace(0,4,9)
        y = np.linspace(0,2,5)
        actual = estimated_grid(xy,z,x,y,KRIGING)
        # Independent ordinary kriging calculation using the unbiasedness constraint.
        system = np.ones((6,6))
        system[:-1,:-1] = cdist(xy,xy)
        system[-1,-1] = 0
        rhs = np.r_[cdist(xy,[[1.5,0.5]]).ravel(),1]
        self.assertAlmostEqual(actual[1,3],np.linalg.solve(system,rhs)[:-1] @ z)
        self.assertAlmostEqual(actual[2,2],7.)
        fitted = estimated_grid(xy,2*xy[:,0]-3*xy[:,1],x,y,CURVATURE)
        np.testing.assert_allclose(fitted,2*x-3*y[:,None],atol=1e-12)
        counts,steps = suggested_geometry(xy)
        np.testing.assert_equal(counts,[100,51])
        np.testing.assert_allclose(steps,[4/99,2/50])

    def test_native_radar_amplitudes_and_per_file_geometry(self):
        with TemporaryDirectory() as root:
            from prospectus2d.projeto import prepare_batch
            x, y = np.meshgrid(np.arange(12), np.arange(6))
            radar = (-1.)**y * (x+1)
            path = Path(root)/"radar.dat"
            np.savetxt(path, np.column_stack((x.ravel(),y.ravel(),radar.ravel()))[::-1])
            actual = prepare(path, nx=12, ny=6, representation="image")
            np.testing.assert_array_equal(actual.z, radar)
            other = Path(root)/"other.dat"
            np.savetxt(other, [[0,0,0],[2,0,1],[0,10,4],[2,10,5]])
            products = prepare_batch([("A",(path,None,None)),("B",(other,None,None))],
                                     (None,None,None), {})
            self.assertEqual(products[0].z.shape,(46,100))
            self.assertEqual(products[1].z.shape,(100,21))

    def test_image_roundtrip_and_exports(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/"survey.csv"
            path.write_text("X,Y,R\n0,0,-1\n4,0,2\n0,2,3\n4,2,-4\n1,1,5\n")
            for kind in ("map","section"):
                for method in (KRIGING,CURVATURE):
                    s = prepare(path, kind=kind, method=method, representation="image",nx=7,ny=5)
                    self.assertEqual((s.kind,s.interpolation,s.representation),(kind,method,"image"))
            s = replace(s, x=np.array([0.,.2,1.,1.5,2.,2.5,4.]))
            s.z.mask = np.zeros(s.z.shape,dtype=bool)
            s.z.mask[2,2] = True
            fig = Figure()
            FigureCanvasAgg(fig)
            ax = draw(fig,s,dict(DEFAULTS,cmap="gray"))
            mesh, = [a for a in ax.collections if isinstance(a,QuadMesh)]
            self.assertTrue(mesh.get_array().mask[2,2])
            np.testing.assert_allclose(mesh.get_coordinates()[0,1:-1,0],(s.x[:-1]+s.x[1:])/2)
            project=Project([Model(s)],0)
            save_project(root/"survey.prs",project)
            self.assertEqual(read_project(root/"survey.prs").models[0].section.representation,"image")
            for fmt in ("prsmod","png","dxf"):
                export_model(project,fig,0,root/("image."+fmt),fmt,80,False)
            dxf = ezdxf.readfile(root/"image.dxf")
            self.assertTrue(len(dxf.blocks.get("GEOMETRY_FILL").query("HATCH")) > 0)
            self.assertEqual(read_project(root/"image.prsmod", standalone=True).models[0].section.representation,"image")

