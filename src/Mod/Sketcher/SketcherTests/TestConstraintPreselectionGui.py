# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileNotice: Part of the FreeCAD project.

import math
import tempfile
import time
import unittest
from pathlib import Path

import FreeCAD
import FreeCADGui
import Part
import Sketcher
import SketcherGui
from PySide6 import QtCore, QtTest, QtWidgets


class SketcherGuiTestCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not FreeCAD.GuiUp:
            raise unittest.SkipTest("Cannot run GUI tests in a CLI environment.")

        FreeCADGui.getMainWindow().show()
        cls.pump_gui_events()

    @staticmethod
    def pump_gui_events(iterations=6, delay=0.01):
        app = QtWidgets.QApplication.instance()
        for _ in range(iterations):
            app.processEvents(QtCore.QEventLoop.AllEvents, int(delay * 1000))
            if delay > 0.0:
                time.sleep(delay)

    @staticmethod
    def build_issue_25840_sketch(sketch):
        # Mirrors the uploaded repro geometry from issue #25840.
        first_line = sketch.addGeometry(
            Part.LineSegment(
                FreeCAD.Vector(-17.60407066, 31.05172348, 0.0),
                FreeCAD.Vector(44.00962448, -33.86270142, 0.0),
            ),
            False,
        )
        second_line = sketch.addGeometry(
            Part.LineSegment(
                FreeCAD.Vector(50.4888, 6.2351, 0.0),
                FreeCAD.Vector(30.973626440922192, -20.12834717, 0.0),
            ),
            False,
        )
        constraint_id = sketch.addConstraint(
            Sketcher.Constraint("PointOnObject", second_line, 2, first_line)
        )
        return constraint_id, FreeCAD.Vector(30.973626440922192, -20.12834717, 0.0)

    @staticmethod
    def classify_preselection(info, expected_constraint_name):
        if not info or not info["ObjectName"]:
            return "none"

        names = info.get("SubElementNames") or []
        if expected_constraint_name in names:
            return "target_constraint"
        if any(name.startswith("Constraint") for name in names):
            return "other_constraint"
        if any(name.startswith("Vertex") for name in names):
            return "vertex"
        if any(name.startswith("Edge") for name in names):
            return "edge"
        if any(name.endswith("_Axis") for name in names):
            return "axis"
        return "other"

    @classmethod
    def scan_preselection_at_viewport(cls, center_coin, expected_constraint_name, span=16, step=2):
        counts = {
            "target_constraint": 0,
            "other_constraint": 0,
            "edge": 0,
            "vertex": 0,
            "other": 0,
            "none": 0,
        }

        for dy in range(-span, span + 1, step):
            for dx in range(-span, span + 1, step):
                coin_point = (center_coin[0] + dx, center_coin[1] + dy)
                info = SketcherGui.getActiveSketchPreselection(coin_point)
                kind = cls.classify_preselection(info, expected_constraint_name)
                counts[kind] += 1

        return counts

    @classmethod
    def find_constraint_probe_viewport_point(
        cls,
        view,
        seed_world_point,
        expected_constraint_name,
        span=64,
        step=8,
    ):
        center_coin = tuple(int(value) for value in view.getPointOnViewport(seed_world_point))
        sum_x = 0
        sum_y = 0
        target_count = 0

        for dy in range(-span, span + 1, step):
            for dx in range(-span, span + 1, step):
                coin_point = (center_coin[0] + dx, center_coin[1] + dy)
                info = SketcherGui.getActiveSketchPreselection(coin_point)
                if cls.classify_preselection(info, expected_constraint_name) != "target_constraint":
                    continue

                sum_x += coin_point[0]
                sum_y += coin_point[1]
                target_count += 1

        if target_count == 0:
            return None

        return (
            int(round(sum_x / target_count)),
            int(round(sum_y / target_count)),
        )

    @classmethod
    def configure_view_state(cls, view, tilt=None):
        view.viewTop()
        cls.pump_gui_events()
        view.fitAll()
        cls.pump_gui_events()

        if tilt is not None:
            base_rotation = view.getCameraOrientation()
            view.setCameraOrientation(tilt.multiply(base_rotation))
            cls.pump_gui_events()
            view.fitAll()
            cls.pump_gui_events()

    @staticmethod
    def constraint_share(counts):
        total_hits = (
            counts["target_constraint"]
            + counts["other_constraint"]
            + counts["edge"]
            + counts["vertex"]
            + counts["other"]
        )
        if total_hits == 0:
            return 0.0
        return counts["target_constraint"] / total_hits

    def setUp(self):
        self.doc = FreeCAD.newDocument("SketchGuiTest")
        self.sketch = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        self.doc.recompute()

        FreeCADGui.getMainWindow().show()
        self.pump_gui_events()
        FreeCADGui.ActiveDocument.setEdit(self.sketch.Name)
        self.pump_gui_events()

        self.view = FreeCADGui.ActiveDocument.ActiveView

    def tearDown(self):
        FreeCADGui.Selection.clearPreselection()
        FreeCADGui.Selection.clearSelection()
        if FreeCADGui.ActiveDocument:
            FreeCADGui.ActiveDocument.resetEdit()
        self.pump_gui_events()

        if self.doc is not None:
            document_name = self.doc.Name
            self.doc = None
            FreeCAD.closeDocument(document_name)
            self.pump_gui_events()

    def prepare_reference_view(self):
        self.sketch.ViewObject.ShowGrid = False
        self.view.setCameraType("Orthographic")
        self.view.viewTop()
        camera = self.view.getCameraNode()
        camera.position.setValue(0, 0, 100)
        camera.height.setValue(100)
        self.pump_gui_events()

    def preselection_names_at(self, point):
        position = tuple(int(value) for value in self.view.getPointOnViewport(point))
        info = SketcherGui.getActiveSketchPreselection(position)
        return info.get("SubElementNames", []) if info else []

    def testHiddenAxesAndOriginAreInvisibleAndUnpickable(self):
        self.prepare_reference_view()
        probes = (
            (FreeCAD.Vector(0, 0, 0), "RootPoint"),
            (FreeCAD.Vector(25, 0, 0), "H_Axis"),
            (FreeCAD.Vector(0, 25, 0), "V_Axis"),
        )
        viewport = self.view.graphicsView().viewport()
        before = viewport.grab().toImage()
        for point, reference in probes:
            self.assertEqual(self.preselection_names_at(point), [reference])

        FreeCADGui.runCommand("Sketcher_ToggleAxes")
        self.pump_gui_events()
        self.assertFalse(self.sketch.ViewObject.ShowAxes)
        after = viewport.grab().toImage()
        _, height = self.view.getSize()
        for point, _ in probes:
            self.assertEqual(self.preselection_names_at(point), [])
            x, y = (int(value) for value in self.view.getPointOnViewport(point))
            region = QtCore.QRect(x - 4, height - y - 5, 9, 9)
            self.assertNotEqual(before.copy(region), after.copy(region))

        FreeCADGui.runCommand("Sketcher_ToggleAxes")
        self.pump_gui_events()
        self.assertTrue(self.sketch.ViewObject.ShowAxes)
        for point, reference in probes:
            self.assertEqual(self.preselection_names_at(point), [reference])

    def testHiddenReferencesDoNotBlockCoincidentGeometry(self):
        self.sketch.addGeometry(
            Part.LineSegment(FreeCAD.Vector(-30, 0, 0), FreeCAD.Vector(30, 0, 0)), False
        )
        self.sketch.addGeometry(
            Part.LineSegment(FreeCAD.Vector(0, -30, 0), FreeCAD.Vector(0, 30, 0)), False
        )
        self.sketch.addGeometry(Part.Point(FreeCAD.Vector(0, 0, 0)), False)
        self.doc.recompute()
        self.prepare_reference_view()
        self.sketch.ViewObject.ShowAxes = False
        self.pump_gui_events()

        viewport = self.view.graphicsView().viewport()
        probes = (
            (FreeCAD.Vector(20, 0, 0), "Edge1"),
            (FreeCAD.Vector(0, 20, 0), "Edge2"),
            (FreeCAD.Vector(0, 0, 0), "Vertex5"),
        )
        _, height = self.view.getSize()
        scale = viewport.devicePixelRatioF()
        for point, name in probes:
            with self.subTest(element=name):
                self.assertEqual(self.preselection_names_at(point), [name])
                FreeCADGui.Selection.clearSelection()
                x, y = self.view.getPointOnViewport(point)
                position = QtCore.QPoint(round(x / scale), round((height - y - 1) / scale))
                QtTest.QTest.mouseMove(viewport, position)
                self.pump_gui_events()
                QtTest.QTest.mouseClick(viewport, QtCore.Qt.LeftButton, pos=position)
                self.pump_gui_events()
                selected = FreeCADGui.Selection.getSelectionEx()
                self.assertEqual(len(selected), 1)
                self.assertEqual(list(selected[0].SubElementNames), [name])

    def testHidingReferencesClearsOnlyReferenceSelections(self):
        self.sketch.addGeometry(
            Part.LineSegment(FreeCAD.Vector(-30, 10, 0), FreeCAD.Vector(30, 10, 0)), False
        )
        self.sketch.addConstraint(Sketcher.Constraint("Distance", 0, 60.0))
        self.sketch.setLabelDistance(0, 10.0)
        self.doc.recompute()
        self.prepare_reference_view()
        for name in ("Edge1", "Constraint1", "H_Axis", "V_Axis", "RootPoint"):
            FreeCADGui.Selection.addSelection(self.sketch, name)

        self.sketch.ViewObject.ShowAxes = False
        self.pump_gui_events()
        for command in (
            "Sketcher_SelectOrigin",
            "Sketcher_SelectHorizontalAxis",
            "Sketcher_SelectVerticalAxis",
        ):
            FreeCADGui.runCommand(command)
        selected = FreeCADGui.Selection.getSelectionEx()
        self.assertEqual(len(selected), 1)
        self.assertEqual(set(selected[0].SubElementNames), {"Edge1", "Constraint1"})
        self.assertEqual(FreeCADGui.ActiveDocument.getInEdit().Object, self.sketch)
        FreeCADGui.Selection.clearSelection()
        probe = self.find_constraint_probe_viewport_point(
            self.view, FreeCAD.Vector(0, 20, 0), "Constraint1", span=48, step=4
        )
        self.assertIsNotNone(probe, "Constraint labels must remain pickable with hidden axes")

    def testHiddenReferenceConstraintsAndVisibilitySurviveReopening(self):
        self.sketch.addGeometry(
            Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(30, 0, 0)), False
        )
        self.sketch.addConstraint(
            [
                Sketcher.Constraint("Coincident", 0, 1, -1, 1),
                Sketcher.Constraint("PointOnObject", 0, 2, -1),
                Sketcher.Constraint("Distance", 0, 30.0),
            ]
        )
        self.doc.recompute()
        self.sketch.ViewObject.ShowAxes = False
        self.assertEqual(self.sketch.solve(), 0)
        self.assertTrue(self.sketch.FullyConstrained)
        self.sketch.setDatum(2, FreeCAD.Units.Quantity("40 mm"))
        self.doc.recompute()
        self.assertAlmostEqual(self.sketch.Shape.Length, 40.0)
        constraints = [
            (c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, c.Value)
            for c in self.sketch.Constraints
        ]
        FreeCADGui.ActiveDocument.resetEdit()

        with tempfile.TemporaryDirectory() as directory:
            filename = str(Path(directory) / "HiddenReferences.FCStd")
            self.doc.saveAs(filename)
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.openDocument(filename)
            self.sketch = self.doc.getObject("Sketch")
            self.assertFalse(self.sketch.ViewObject.ShowAxes)
            self.assertEqual(
                [
                    (c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, c.Value)
                    for c in self.sketch.Constraints
                ],
                constraints,
            )
            self.assertEqual(self.sketch.solve(), 0)
            self.assertTrue(self.sketch.FullyConstrained)
            self.assertAlmostEqual(self.sketch.Shape.Length, 40.0)
            FreeCADGui.ActiveDocument.setEdit(self.sketch.Name)
            self.pump_gui_events()
            self.assertEqual(FreeCADGui.ActiveDocument.getInEdit().Object, self.sketch)
            self.view = FreeCADGui.ActiveDocument.ActiveView
            self.prepare_reference_view()
            point = FreeCAD.Vector(-20, 0, 0)
            self.assertEqual(self.preselection_names_at(point), [])
            viewport = self.view.graphicsView().viewport()
            hidden = viewport.grab().toImage()
            self.sketch.ViewObject.ShowAxes = True
            self.pump_gui_events()
            shown = viewport.grab().toImage()
            x, y = (int(value) for value in self.view.getPointOnViewport(point))
            _, height = self.view.getSize()
            region = QtCore.QRect(x - 4, height - y - 5, 9, 9)
            self.assertNotEqual(hidden.copy(region), shown.copy(region))

    def testPointOnObjectPreselectionMatchesTiltedHitArea(self):
        constraint_id, self.probe_point = self.build_issue_25840_sketch(self.sketch)
        self.expected_constraint_name = f"Constraint{constraint_id + 1}"
        self.doc.recompute()
        self.pump_gui_events()

        tilt_y = FreeCAD.Rotation(FreeCAD.Vector(0, 1, 0), 2.0)

        counts_by_state = {}
        for name, tilt in {
            "exact_top": None,
            "tilt_y_2deg": tilt_y,
        }.items():
            self.configure_view_state(self.view, tilt)
            probe_point = self.find_constraint_probe_viewport_point(
                self.view,
                self.probe_point,
                self.expected_constraint_name,
            )
            self.assertIsNotNone(probe_point)
            counts_by_state[name] = self.scan_preselection_at_viewport(
                probe_point,
                self.expected_constraint_name,
                span=12,
            )

        exact_top = counts_by_state["exact_top"]
        tilt_y = counts_by_state["tilt_y_2deg"]
        max_tilt_hits = tilt_y["target_constraint"]
        exact_top_share = self.constraint_share(exact_top)

        detail = (
            f"exact_top={exact_top}, tilt_y_2deg={tilt_y}, "
            f"constraint_share={exact_top_share:.3f}"
        )

        self.assertGreater(max_tilt_hits, 0, detail)
        self.assertGreater(exact_top["target_constraint"], 0, detail)
        self.assertGreaterEqual(
            exact_top["target_constraint"],
            int(max_tilt_hits * 0.8),
            detail,
        )
        self.assertGreaterEqual(
            exact_top_share,
            0.20,
            detail,
        )

    def testPointMarkerWinsOverOverlappingConstraintLabel(self):
        start_point = FreeCAD.Vector(80.0, 100.0, 0.0)
        end_point = FreeCAD.Vector(120.0, 140.0, 0.0)
        marker_point = FreeCAD.Vector(92.0, 88.0, 0.0)

        line_id = self.sketch.addGeometry(
            Part.LineSegment(start_point, end_point),
            False,
        )
        self.sketch.addGeometry(Part.Point(marker_point), False)
        self.doc.recompute()
        self.pump_gui_events()

        self.configure_view_state(self.view)

        marker_coin = tuple(int(value) for value in self.view.getPointOnViewport(marker_point))

        vertex_offsets = []
        for dy in range(-12, 13, 2):
            for dx in range(-12, 13, 2):
                probe_coin = (marker_coin[0] + dx, marker_coin[1] + dy)
                probe_info = SketcherGui.getActiveSketchPreselection(probe_coin)
                probe_kind = self.classify_preselection(probe_info, "Constraint0")
                if probe_kind == "vertex":
                    vertex_offsets.append((dx, dy))

        constraint_id = self.sketch.addConstraint(
            Sketcher.Constraint("Distance", line_id, 1, line_id, 2, 40.0)
        )
        self.sketch.setLabelDistance(constraint_id, -12.0 * math.sqrt(2.0))
        self.sketch.setLabelPosition(constraint_id, 0.0)
        self.expected_constraint_name = f"Constraint{constraint_id + 1}"
        self.doc.recompute()
        self.pump_gui_events()

        marker_info = SketcherGui.getActiveSketchPreselection(marker_coin)
        marker_kind = self.classify_preselection(marker_info, self.expected_constraint_name)

        probe_results = []
        for dx, dy in vertex_offsets:
            probe_coin = (marker_coin[0] + dx, marker_coin[1] + dy)
            probe_info = SketcherGui.getActiveSketchPreselection(probe_coin)
            probe_kind = self.classify_preselection(probe_info, self.expected_constraint_name)
            probe_results.append((dx, dy, probe_kind, probe_info))

        unexpected_probe_results = [result for result in probe_results if result[2] != "vertex"]

        detail = (
            f"marker_info={marker_info}, vertex_offsets={vertex_offsets}, "
            f"probe_results={probe_results}, marker_coin={marker_coin}"
        )

        self.assertGreater(len(vertex_offsets), 0, detail)
        self.assertEqual(marker_kind, "vertex", detail)
        self.assertEqual(unexpected_probe_results, [], detail)

    def testCurveWinsOverOverlappingDistanceDimensionLine(self):
        start_point = FreeCAD.Vector(80.0, 100.0, 0.0)
        end_point = FreeCAD.Vector(130.0, 100.0, 0.0)
        midpoint = (start_point + end_point) * 0.5

        line_id = self.sketch.addGeometry(
            Part.LineSegment(start_point, end_point),
            False,
        )
        self.doc.recompute()
        self.pump_gui_events()

        self.configure_view_state(self.view)

        midpoint_coin = tuple(int(value) for value in self.view.getPointOnViewport(midpoint))

        edge_offsets = []
        for dy in range(-10, 11, 2):
            for dx in range(-16, 17, 2):
                probe_coin = (midpoint_coin[0] + dx, midpoint_coin[1] + dy)
                probe_info = SketcherGui.getActiveSketchPreselection(probe_coin)
                probe_kind = self.classify_preselection(probe_info, "Constraint0")
                if probe_kind == "edge":
                    edge_offsets.append((dx, dy))

        constraint_id = self.sketch.addConstraint(
            Sketcher.Constraint(
                "Distance",
                line_id,
                1,
                line_id,
                2,
                start_point.distanceToPoint(end_point),
            )
        )
        self.sketch.setLabelDistance(constraint_id, 0.0)
        self.sketch.setLabelPosition(constraint_id, 12.0)
        self.expected_constraint_name = f"Constraint{constraint_id + 1}"
        self.doc.recompute()
        self.pump_gui_events()

        probe_results = []
        for dx, dy in edge_offsets:
            probe_coin = (midpoint_coin[0] + dx, midpoint_coin[1] + dy)
            probe_info = SketcherGui.getActiveSketchPreselection(probe_coin)
            probe_kind = self.classify_preselection(probe_info, self.expected_constraint_name)
            probe_results.append((dx, dy, probe_kind, probe_info))

        unexpected_probe_results = [result for result in probe_results if result[2] != "edge"]

        detail = (
            f"edge_offsets={edge_offsets}, probe_results={probe_results}, "
            f"midpoint_coin={midpoint_coin}"
        )

        self.assertGreater(len(edge_offsets), 0, detail)
        self.assertEqual(unexpected_probe_results, [], detail)

    def testDistanceDatumTextWinsOverOverlappingCurve(self):
        start_point = FreeCAD.Vector(80.0, 100.0, 0.0)
        end_point = FreeCAD.Vector(130.0, 100.0, 0.0)
        midpoint = (start_point + end_point) * 0.5

        line_id = self.sketch.addGeometry(
            Part.LineSegment(start_point, end_point),
            False,
        )
        self.doc.recompute()
        self.pump_gui_events()

        self.configure_view_state(self.view)

        midpoint_coin = tuple(int(value) for value in self.view.getPointOnViewport(midpoint))

        before_info = SketcherGui.getActiveSketchPreselection(midpoint_coin)
        before_kind = self.classify_preselection(before_info, "Constraint0")

        constraint_id = self.sketch.addConstraint(
            Sketcher.Constraint(
                "Distance",
                line_id,
                1,
                line_id,
                2,
                start_point.distanceToPoint(end_point),
            )
        )
        self.sketch.setLabelDistance(constraint_id, 0.0)
        self.sketch.setLabelPosition(constraint_id, 0.0)
        self.expected_constraint_name = f"Constraint{constraint_id + 1}"
        self.doc.recompute()
        self.pump_gui_events()

        text_coin = self.find_constraint_probe_viewport_point(
            self.view,
            midpoint,
            self.expected_constraint_name,
            span=32,
            step=2,
        )
        after_info = (
            SketcherGui.getActiveSketchPreselection(text_coin) if text_coin is not None else None
        )
        after_kind = self.classify_preselection(after_info, self.expected_constraint_name)

        detail = (
            f"before_info={before_info}, after_info={after_info}, "
            f"midpoint_coin={midpoint_coin}, text_coin={text_coin}"
        )

        self.assertEqual(before_kind, "edge", detail)
        self.assertIsNotNone(text_coin, detail)
        self.assertEqual(after_kind, "target_constraint", detail)

    def testAngleDatumTextWinsOverHorizontalAxis(self):
        first_line = self.sketch.addGeometry(
            Part.LineSegment(
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(50.0, 50.0 * math.tan(math.radians(30.0)), 0.0),
            ),
            False,
        )
        second_line = self.sketch.addGeometry(
            Part.LineSegment(
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(50.0, -50.0 * math.tan(math.radians(30.0)), 0.0),
            ),
            False,
        )
        self.doc.recompute()
        self.pump_gui_events()

        self.configure_view_state(self.view)

        # The angle bisector is the horizontal axis, so the label text will be centered at
        # x=20, y=0.
        text_center = FreeCAD.Vector(20.0, 0.0, 0.0)
        before_info = SketcherGui.getActiveSketchPreselection(
            tuple(int(value) for value in self.view.getPointOnViewport(text_center))
        )
        before_kind = self.classify_preselection(before_info, "Constraint0")

        constraint_id = self.sketch.addConstraint(
            Sketcher.Constraint(
                "Angle",
                first_line,
                1,
                second_line,
                1,
                math.radians(-60.0),
            )
        )
        self.sketch.setLabelDistance(constraint_id, 10.0)
        self.expected_constraint_name = f"Constraint{constraint_id + 1}"
        self.doc.recompute()
        self.pump_gui_events()

        text_coin = self.find_constraint_probe_viewport_point(
            self.view,
            text_center,
            self.expected_constraint_name,
            span=32,
            step=2,
        )
        info = SketcherGui.getActiveSketchPreselection(text_coin) if text_coin is not None else None
        kind = self.classify_preselection(info, self.expected_constraint_name)

        detail = (
            f"before_info={before_info}, before_kind={before_kind}, "
            f"info={info}, kind={kind}, text_center={text_center}, text_coin={text_coin}"
        )

        self.assertEqual(before_kind, "axis", detail)
        self.assertIsNotNone(text_coin, detail)
        self.assertEqual(kind, "target_constraint", detail)
