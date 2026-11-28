# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *   Copyright (c) 2011 Juergen Riegel <FreeCAD@juergen-riegel.net>        *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   This program is distributed in the hope that it will be useful,       *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with this program; if not, write to the Free Software   *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************

import unittest

import FreeCAD
import Part
from pivy import coin

App = FreeCAD


class TestBoolean(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("PartDesignTestBoolean")

    def testBooleanFuseCase(self):
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.Box = self.Doc.addObject("PartDesign::AdditiveBox", "Box")
        self.Box.Length = 10
        self.Box.Width = 10
        self.Box.Height = 10
        self.Body.addObject(self.Box)
        self.Doc.recompute()
        self.Body001 = self.Doc.addObject("PartDesign::Body", "Body001")
        self.Box001 = self.Doc.addObject("PartDesign::AdditiveBox", "Box001")
        self.Box001.Length = 10
        self.Box001.Width = 10
        self.Box001.Height = 10
        self.Box001.Placement.Base = App.Vector(-5, 0, 0)
        self.Body001.addObject(self.Box001)
        self.Doc.recompute()
        self.BooleanFuse = self.Doc.addObject("PartDesign::Boolean", "BooleanFuse")
        self.Body001.addObject(self.BooleanFuse)
        self.Doc.recompute()
        self.BooleanFuse.setObjects(
            [
                self.Body,
            ]
        )
        self.BooleanFuse.Type = 0
        self.Doc.recompute()
        self.assertAlmostEqual(self.BooleanFuse.Shape.Volume, 1500)

    def testFullySuppressedBinderIsNoOpForFuseAndCut(self):
        source = self.Doc.addObject("PartDesign::Body", "SourceBody")
        tool = source.newObject("PartDesign::AdditiveBox", "Tool")
        tool.Length = tool.Width = tool.Height = 2
        tool.Placement.Base = App.Vector(9, 0, 0)
        binder = self.Doc.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(source, [""])]

        features = []
        for operation, volume in (("Fuse", 1004), ("Cut", 996)):
            body = self.Doc.addObject("PartDesign::Body", operation + "Body")
            base = body.newObject("PartDesign::AdditiveBox", operation + "Base")
            base.Length = base.Width = base.Height = 10
            feature = body.newObject("PartDesign::Boolean", operation)
            feature.Type = operation
            feature.EmptyPassthrough = True
            feature.setObjects([binder])
            features.append((body, feature, volume))
        self.Doc.recompute()
        for body, feature, volume in features:
            self.assertTrue(feature.isValid(), feature.getStatusString())
            self.assertAlmostEqual(body.Shape.Volume, volume)

        tool.Suppressed = True
        self.Doc.recompute()
        self.assertTrue(source.isValid())
        self.assertTrue(binder.isValid())
        self.assertTrue(binder.Shape.isNull())
        for body, feature, _ in features:
            with self.subTest(operation=feature.Type):
                self.assertTrue(feature.isValid(), feature.getStatusString())
                self.assertTrue(body.isValid(), body.getStatusString())
                self.assertAlmostEqual(feature.Shape.Volume, 1000)
                self.assertAlmostEqual(body.Shape.Volume, 1000)

        tool.Suppressed = False
        self.Doc.recompute()
        for body, feature, volume in features:
            self.assertTrue(feature.isValid(), feature.getStatusString())
            self.assertAlmostEqual(body.Shape.Volume, volume)

    def testFullySuppressedBinderDoesNotSkipOtherTools(self):
        source = self.Doc.addObject("PartDesign::Body", "SourceBody")
        suppressed = source.newObject("PartDesign::AdditiveBox", "SuppressedTool")
        suppressed.Suppressed = True
        binder = self.Doc.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(source, [""])]
        tool = self.Doc.addObject("Part::Box", "Tool")
        tool.Length = tool.Width = tool.Height = 2
        tool.Placement.Base = App.Vector(9, 0, 0)

        for operation, volume in (("Fuse", 1004), ("Cut", 996)):
            body = self.Doc.addObject("PartDesign::Body", operation + "Body")
            base = body.newObject("PartDesign::AdditiveBox", operation + "Base")
            base.Length = base.Width = base.Height = 10
            feature = body.newObject("PartDesign::Boolean", operation)
            feature.Type = operation
            feature.EmptyPassthrough = True
            feature.setObjects([binder, tool])
            self.Doc.recompute()
            with self.subTest(operation=operation):
                self.assertTrue(binder.isValid())
                self.assertTrue(binder.Shape.isNull())
                self.assertTrue(feature.isValid(), feature.getStatusString())
                self.assertAlmostEqual(body.Shape.Volume, volume)

    def testOtherEmptyBinderToolsRemainErrors(self):
        source = self.Doc.addObject("PartDesign::Body", "SourceBody")
        source.newObject("PartDesign::AdditiveBox", "SuppressedTool").Suppressed = True
        empty = self.Doc.addObject("Part::Feature", "Empty")
        cases = (
            ("PlainEmpty", empty, "", ("Fuse", "Cut")),
            ("Unresolved", source, "Face999", ("Fuse", "Cut")),
            ("Common", source, "", ("Common",)),
        )
        for name, support, sub, operations in cases:
            binder = self.Doc.addObject("PartDesign::SubShapeBinder", name + "Binder")
            binder.Support = [(support, [sub])]
            for operation in operations:
                body = self.Doc.addObject("PartDesign::Body", name + operation + "Body")
                base = body.newObject("PartDesign::AdditiveBox", name + operation + "Base")
                base.Length = base.Width = base.Height = 10
                feature = body.newObject("PartDesign::Boolean", name + operation)
                feature.Type = operation
                feature.setObjects([binder])
                self.Doc.recompute()
                with self.subTest(support=name, operation=operation):
                    self.assertTrue(binder.isValid())
                    self.assertTrue(binder.Shape.isNull())
                    self.assertFalse(feature.isValid())
                    self.assertIn("Tool shape is null", feature.getStatusString())

    def testBooleanCutCase(self):
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.Box = self.Doc.addObject("PartDesign::AdditiveBox", "Box")
        self.Box.Length = 10
        self.Box.Width = 10
        self.Box.Height = 10
        self.Body.addObject(self.Box)
        self.Doc.recompute()
        self.Body001 = self.Doc.addObject("PartDesign::Body", "Body001")
        self.Box001 = self.Doc.addObject("PartDesign::AdditiveBox", "Box001")
        self.Box001.Length = 10
        self.Box001.Width = 10
        self.Box001.Height = 10
        self.Box001.Placement.Base = App.Vector(-5, 0, 0)
        self.Body001.addObject(self.Box001)
        self.Doc.recompute()
        self.BooleanCut = self.Doc.addObject("PartDesign::Boolean", "BooleanCut")
        self.Body001.addObject(self.BooleanCut)
        self.Doc.recompute()
        self.BooleanCut.setObjects(
            [
                self.Body,
            ]
        )
        self.BooleanCut.Type = 1
        self.Doc.recompute()
        self.assertAlmostEqual(self.BooleanCut.Shape.Volume, 500)

    def testBinderOperationsWrapExistingBinderAndRecover(self):
        source = self.Doc.addObject("PartDesign::Body", "Source")
        tool = source.newObject("PartDesign::AdditiveBox", "Tool")
        tool.Length = tool.Width = tool.Height = 2
        tool.Placement.Base = App.Vector(9, 0, 0)
        binder = self.Doc.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(source, [""])]
        features = []
        for operation, volume in (("Fuse", 1004), ("Cut", 996), ("Common", 4)):
            body = self.Doc.addObject("PartDesign::Body", operation + "Body")
            body.newObject("PartDesign::AdditiveBox", operation + "Base")
            feature = body.newObject("PartDesign::BinderBoolean", operation)
            feature.Type = operation
            feature.setObjects([binder])
            features.append((body, feature, volume))
        self.Doc.recompute()
        for body, feature, volume in features:
            self.assertTrue(feature.isValid(), feature.getStatusString())
            self.assertEqual(feature.Group, [binder])
            self.assertAlmostEqual(body.Shape.Volume, volume)

        self.Doc.openTransaction("Suppress binder source")
        tool.Suppressed = True
        self.Doc.recompute()
        self.Doc.commitTransaction()
        for body, feature, _ in features:
            self.assertTrue(feature.isValid(), feature.getStatusString())
            self.assertAlmostEqual(body.Shape.Volume, 1000)

        self.Doc.undo()
        self.Doc.recompute()
        for body, feature, volume in features:
            self.assertTrue(feature.isValid(), feature.getStatusString())
            self.assertAlmostEqual(body.Shape.Volume, volume)
        self.Doc.redo()
        self.Doc.recompute()
        for body, feature, _ in features:
            self.assertTrue(feature.isValid(), feature.getStatusString())
            self.assertAlmostEqual(body.Shape.Volume, 1000)
        tool.Suppressed = False
        self.Doc.recompute()
        for body, feature, volume in features:
            self.assertTrue(feature.isValid(), feature.getStatusString())
            self.assertAlmostEqual(body.Shape.Volume, volume)

    def testEmptyPassthroughAcceptsAllValidEmptyToolKinds(self):
        empty = self.Doc.addObject("Part::Feature", "Empty")
        compound = self.Doc.addObject("Part::Feature", "EmptyCompound")
        compound.Shape = Part.makeCompound([])
        empty_body = self.Doc.addObject("PartDesign::Body", "EmptyBody")
        suppressed = self.Doc.addObject("PartDesign::Body", "SuppressedBody")
        suppressed.newObject("PartDesign::AdditiveBox", "SuppressedTool").Suppressed = True
        binder = self.Doc.addObject("PartDesign::SubShapeBinder", "EmptyBinder")
        binder.Support = [(empty, [""])]
        detached = self.Doc.addObject("PartDesign::SubShapeBinder", "DetachedBinder")
        detached.BindMode = "Detached"
        detached.BindCopyOnChange = "Mutated"
        self.Doc.recompute()
        candidates = (empty, compound, empty_body, suppressed, binder, detached)
        for operation in ("Fuse", "Cut", "Common"):
            body = self.Doc.addObject("PartDesign::Body", operation + "Body")
            body.newObject("PartDesign::AdditiveBox", operation + "Base")
            feature = body.newObject("PartDesign::Boolean", operation)
            feature.Type = operation
            for tool in candidates:
                with self.subTest(operation=operation, tool=tool.Name):
                    feature.EmptyPassthrough = False
                    feature.setObjects([tool])
                    self.Doc.recompute()
                    if tool.Shape.isNull():
                        self.assertFalse(feature.isValid())
                        self.assertIn("Tool shape is null", feature.getStatusString())
                    feature.EmptyPassthrough = True
                    self.Doc.recompute()
                    self.assertTrue(feature.isValid(), feature.getStatusString())
                    self.assertTrue(body.isValid(), body.getStatusString())
                    self.assertAlmostEqual(body.Shape.Volume, 1000)

    def testEmptyPassthroughKeepsLiveToolsAndRejectsUnresolvedReferences(self):
        empty = self.Doc.addObject("Part::Feature", "Empty")
        live = self.Doc.addObject("Part::Box", "Live")
        live.Length = live.Width = live.Height = 2
        live.Placement.Base = App.Vector(9, 0, 0)
        unresolved = self.Doc.addObject("PartDesign::SubShapeBinder", "Unresolved")
        unresolved.Support = [(empty, ["Face999"])]
        for operation, volume in (("Fuse", 1004), ("Cut", 996), ("Common", 4)):
            body = self.Doc.addObject("PartDesign::Body", operation + "Body")
            body.newObject("PartDesign::AdditiveBox", operation + "Base")
            feature = body.newObject("PartDesign::Boolean", operation)
            feature.Type = operation
            feature.EmptyPassthrough = True
            feature.setObjects([empty, live])
            self.Doc.recompute()
            with self.subTest(operation=operation):
                self.assertTrue(feature.isValid(), feature.getStatusString())
                self.assertAlmostEqual(body.Shape.Volume, volume)
                feature.setObjects([unresolved, live])
                self.Doc.recompute()
                self.assertFalse(feature.isValid())

    def testEmptyPassthroughDoesNotIgnoreInvalidToolsOrEmptyBase(self):
        invalid = self.Doc.addObject("PartDesign::Body", "InvalidBody")
        invalid.addProperty("App::PropertyFloat", "InvalidLength")
        tool = invalid.newObject("PartDesign::AdditiveBox", "InvalidTool")
        tool.setExpression("Length", "href(InvalidBody.InvalidLength)")
        empty = self.Doc.addObject("Part::Feature", "Empty")
        for operation in ("Fuse", "Cut", "Common"):
            body = self.Doc.addObject("PartDesign::Body", operation + "Body")
            base = body.newObject("PartDesign::AdditiveBox", operation + "Base")
            feature = body.newObject("PartDesign::Boolean", operation)
            feature.Type = operation
            feature.EmptyPassthrough = True
            feature.setObjects([tool])
            self.Doc.recompute()
            with self.subTest(operation=operation):
                self.assertFalse(tool.isValid())
                self.assertFalse(feature.recompute())
                self.assertFalse(feature.isValid())
                feature.setObjects([empty])
                base.Shape = Part.makeCompound([])
                self.assertFalse(feature.recompute())
                self.assertIn("invalid base shape", feature.getStatusString())

    def testBinderOperationsKeepOtherLiveBinders(self):
        source = self.Doc.addObject("PartDesign::Body", "SuppressedSource")
        source.newObject("PartDesign::AdditiveBox", "Suppressed").Suppressed = True
        empty = self.Doc.addObject("PartDesign::SubShapeBinder", "EmptyBinder")
        empty.Support = [(source, [""])]
        tool = self.Doc.addObject("Part::Box", "LiveTool")
        tool.Length = tool.Width = tool.Height = 2
        tool.Placement.Base = App.Vector(9, 0, 0)
        live = self.Doc.addObject("PartDesign::SubShapeBinder", "LiveBinder")
        live.Support = [(tool, [""])]
        for operation, volume in (("Fuse", 1004), ("Cut", 996), ("Common", 4)):
            body = self.Doc.addObject("PartDesign::Body", operation + "Body")
            body.newObject("PartDesign::AdditiveBox", operation + "Base")
            feature = body.newObject("PartDesign::BinderBoolean", operation)
            feature.Type = operation
            feature.setObjects([empty, live])
            self.Doc.recompute()
            with self.subTest(operation=operation):
                self.assertTrue(feature.isValid(), feature.getStatusString())
                self.assertAlmostEqual(body.Shape.Volume, volume)

    def testBinderOperationsRejectOtherToolsAndInvalidEmptyInputs(self):
        tool = self.Doc.addObject("Part::Box", "Tool")
        empty = self.Doc.addObject("Part::Feature", "Empty")
        source = self.Doc.addObject("PartDesign::Body", "Source")
        source.newObject("PartDesign::AdditiveBox", "SourceBox").Suppressed = True
        face = self.Doc.addObject("PartDesign::SubShapeBinder", "FaceBinder")
        face.Support = [(tool, ["Face1"])]
        plain_empty = self.Doc.addObject("PartDesign::SubShapeBinder", "PlainEmptyBinder")
        plain_empty.Support = [(empty, [""])]
        unresolved = self.Doc.addObject("PartDesign::SubShapeBinder", "UnresolvedBinder")
        unresolved.Support = [(source, ["Face999"])]
        body = self.Doc.addObject("PartDesign::Body", "Target")
        body.newObject("PartDesign::AdditiveBox", "Base")
        feature = body.newObject("PartDesign::BinderBoolean", "BinderFeature")
        for operation in ("Fuse", "Cut", "Common"):
            for candidate, message in (
                (tool, "valid SubShapeBinder tools"),
                (source, "valid SubShapeBinder tools"),
                (face, "must contain a solid"),
                (plain_empty, "Tool shape is null"),
                (unresolved, "Tool shape is null"),
            ):
                feature.Type = operation
                feature.Group = [candidate]
                self.Doc.recompute()
                with self.subTest(operation=operation, tool=candidate.Name):
                    self.assertFalse(feature.isValid())
                    self.assertIn(message, feature.getStatusString())
        feature.Group = []
        self.Doc.recompute()
        self.assertFalse(feature.isValid())
        self.assertIn("No SubShapeBinder tools", feature.getStatusString())

    def testAdditiveBinderInitializesBodyButCutAndCommonNeedBase(self):
        tool = self.Doc.addObject("Part::Box", "Tool")
        binder = self.Doc.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(tool, [""])]
        for operation in ("Fuse", "Cut", "Common"):
            body = self.Doc.addObject("PartDesign::Body", operation + "Body")
            if operation == "Fuse":
                body.addObject(binder)
            feature = body.newObject("PartDesign::BinderBoolean", operation)
            feature.Type = operation
            feature.setObjects([binder])
            self.Doc.recompute()
            with self.subTest(operation=operation):
                if operation == "Fuse":
                    self.assertTrue(feature.isValid(), feature.getStatusString())
                    self.assertAlmostEqual(body.Shape.Volume, 1000)
                else:
                    self.assertFalse(feature.isValid())
                    self.assertIn("without BaseFeature", feature.getStatusString())

    def testBooleanCommonCase(self):
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.Box = self.Doc.addObject("PartDesign::AdditiveBox", "Box")
        self.Box.Length = 10
        self.Box.Width = 10
        self.Box.Height = 10
        self.Body.addObject(self.Box)
        self.Doc.recompute()
        self.Body001 = self.Doc.addObject("PartDesign::Body", "Body001")
        self.Box001 = self.Doc.addObject("PartDesign::AdditiveBox", "Box001")
        self.Box001.Length = 10
        self.Box001.Width = 10
        self.Box001.Height = 10
        self.Box001.Placement.Base = App.Vector(-5, 0, 0)
        self.Body001.addObject(self.Box001)
        self.Doc.recompute()
        self.BooleanCommon = self.Doc.addObject("PartDesign::Boolean", "BooleanCommon")
        self.Body001.addObject(self.BooleanCommon)
        self.Doc.recompute()
        self.BooleanCommon.setObjects(
            [
                self.Body,
            ]
        )
        self.BooleanCommon.Type = 2
        self.Doc.recompute()
        self.assertAlmostEqual(self.BooleanCommon.Shape.Volume, 500)

    def testBooleanCutUsesActiveBodyPlacement(self):
        self.Body = self.Doc.addObject("PartDesign::Body", "ToolBody")
        self.Body.Placement.Base = App.Vector(25, 0, 0)
        self.Box = self.Doc.addObject("PartDesign::AdditiveBox", "ToolBox")
        self.Box.Length = 10
        self.Box.Width = 10
        self.Box.Height = 10
        self.Body.addObject(self.Box)
        self.Doc.recompute()

        self.Body001 = self.Doc.addObject("PartDesign::Body", "ActiveBody")
        self.Body001.Placement.Base = App.Vector(20, 0, 0)
        self.Box001 = self.Doc.addObject("PartDesign::AdditiveBox", "BaseBox")
        self.Box001.Length = 10
        self.Box001.Width = 10
        self.Box001.Height = 10
        self.Body001.addObject(self.Box001)
        self.Doc.recompute()

        self.BooleanCut = self.Doc.addObject("PartDesign::Boolean", "BooleanCut")
        self.Body001.addObject(self.BooleanCut)
        self.BooleanCut.setObjects([self.Body])
        self.BooleanCut.Type = 1
        self.Doc.recompute()

        self.assertAlmostEqual(self.BooleanCut.Shape.Volume, 500)
        self.assertAlmostEqual(self.BooleanCut.Shape.BoundBox.XMin, 0)
        self.assertAlmostEqual(self.BooleanCut.Shape.BoundBox.XMax, 5)

    def testBooleanCutUsesActiveBodyGlobalPlacement(self):
        container = self.Doc.addObject("App::Part", "Part")
        container.Placement.Base = App.Vector(100, 0, 0)

        self.Body = self.Doc.addObject("PartDesign::Body", "ToolBody")
        container.addObject(self.Body)
        self.Body.Placement.Base = App.Vector(25, 0, 0)
        self.Box = self.Doc.addObject("PartDesign::AdditiveBox", "ToolBox")
        self.Box.Length = 10
        self.Box.Width = 10
        self.Box.Height = 10
        self.Body.addObject(self.Box)
        self.Doc.recompute()

        self.Body001 = self.Doc.addObject("PartDesign::Body", "ActiveBody")
        container.addObject(self.Body001)
        self.Body001.Placement.Base = App.Vector(20, 0, 0)
        self.Box001 = self.Doc.addObject("PartDesign::AdditiveBox", "BaseBox")
        self.Box001.Length = 10
        self.Box001.Width = 10
        self.Box001.Height = 10
        self.Body001.addObject(self.Box001)
        self.Doc.recompute()

        self.BooleanCut = self.Doc.addObject("PartDesign::Boolean", "BooleanCut")
        self.Body001.addObject(self.BooleanCut)
        self.BooleanCut.setObjects([self.Body])
        self.assertIn(self.Body, container.Group)
        self.BooleanCut.Type = 1
        self.Doc.recompute()

        self.assertAlmostEqual(self.BooleanCut.Shape.Volume, 500)
        self.assertAlmostEqual(self.BooleanCut.Shape.BoundBox.XMin, 0)
        self.assertAlmostEqual(self.BooleanCut.Shape.BoundBox.XMax, 5)

    def testBooleanCutUsesNestedContainerGlobalPlacement(self):
        outer = self.Doc.addObject("App::Part", "OuterPart")
        outer.Placement.Base = App.Vector(100, 0, 0)
        inner = self.Doc.addObject("App::Part", "InnerPart")
        outer.addObject(inner)
        inner.Placement.Base = App.Vector(10, 0, 0)

        self.Body = self.Doc.addObject("PartDesign::Body", "ToolBody")
        inner.addObject(self.Body)
        self.Body.Placement.Base = App.Vector(25, 0, 0)
        self.Box = self.Doc.addObject("PartDesign::AdditiveBox", "ToolBox")
        self.Box.Length = 10
        self.Box.Width = 10
        self.Box.Height = 10
        self.Body.addObject(self.Box)
        self.Doc.recompute()

        self.Body001 = self.Doc.addObject("PartDesign::Body", "ActiveBody")
        inner.addObject(self.Body001)
        self.Body001.Placement.Base = App.Vector(20, 0, 0)
        self.Box001 = self.Doc.addObject("PartDesign::AdditiveBox", "BaseBox")
        self.Box001.Length = 10
        self.Box001.Width = 10
        self.Box001.Height = 10
        self.Body001.addObject(self.Box001)
        self.Doc.recompute()

        self.BooleanCut = self.Doc.addObject("PartDesign::Boolean", "BooleanCut")
        self.Body001.addObject(self.BooleanCut)
        self.BooleanCut.setObjects([self.Body])
        self.assertIn(self.Body, inner.Group)
        self.BooleanCut.Type = 1
        self.Doc.recompute()

        self.assertAlmostEqual(self.BooleanCut.Shape.Volume, 500)
        self.assertAlmostEqual(self.BooleanCut.Shape.BoundBox.XMin, 0)
        self.assertAlmostEqual(self.BooleanCut.Shape.BoundBox.XMax, 5)

    def testBooleanCutUsesDifferentContainerGlobalPlacements(self):
        tool_container = self.Doc.addObject("App::Part", "ToolContainer")
        tool_container.Placement.Base = App.Vector(100, 0, 0)
        active_container = self.Doc.addObject("App::Part", "ActiveContainer")
        active_container.Placement.Base = App.Vector(200, 0, 0)

        self.Body = self.Doc.addObject("PartDesign::Body", "ToolBody")
        tool_container.addObject(self.Body)
        self.Body.Placement.Base = App.Vector(25, 0, 0)
        self.Box = self.Doc.addObject("PartDesign::AdditiveBox", "ToolBox")
        self.Box.Length = 10
        self.Box.Width = 10
        self.Box.Height = 10
        self.Body.addObject(self.Box)
        self.Doc.recompute()

        self.Body001 = self.Doc.addObject("PartDesign::Body", "ActiveBody")
        active_container.addObject(self.Body001)
        self.Body001.Placement.Base = App.Vector(-80, 0, 0)
        self.Box001 = self.Doc.addObject("PartDesign::AdditiveBox", "BaseBox")
        self.Box001.Length = 10
        self.Box001.Width = 10
        self.Box001.Height = 10
        self.Body001.addObject(self.Box001)
        self.Doc.recompute()

        self.BooleanCut = self.Doc.addObject("PartDesign::Boolean", "BooleanCut")
        self.Body001.addObject(self.BooleanCut)
        self.BooleanCut.setObjects([self.Body])
        self.assertIn(self.Body, tool_container.Group)
        self.BooleanCut.Type = 1
        self.Doc.recompute()

        self.assertAlmostEqual(self.BooleanCut.Shape.Volume, 500)
        self.assertAlmostEqual(self.BooleanCut.Shape.BoundBox.XMin, 0)
        self.assertAlmostEqual(self.BooleanCut.Shape.BoundBox.XMax, 5)

    def testBooleanFirstFeatureUsesSourcePlacement(self):
        box = self.Doc.addObject("Part::Box", "Box")
        box.Length = 10
        box.Width = 10
        box.Height = 10
        box.Placement.Base = App.Vector(20, 0, 0)

        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.BooleanFuse = self.Doc.addObject("PartDesign::Boolean", "BooleanFuse")
        self.Body.addObject(self.BooleanFuse)
        self.assertFalse(self.BooleanFuse.UseLegacyBodyPlacement)
        self.BooleanFuse.setObjects([box])
        self.BooleanFuse.Type = 0
        self.Doc.recompute()

        self.assertAlmostEqual(self.Body.Shape.BoundBox.XMin, 20)
        self.assertAlmostEqual(self.Body.Shape.BoundBox.XMax, 30)

    def testBooleanFirstFeatureUsesSubShapeBinderPlacement(self):
        box = self.Doc.addObject("Part::Box", "Box")
        box.Length = 10
        box.Width = 10
        box.Height = 10
        box.Placement.Base = App.Vector(20, 0, 0)

        binder = self.Doc.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [box]
        self.Doc.recompute()

        self.assertAlmostEqual(binder.Shape.BoundBox.XMin, 20)
        self.assertAlmostEqual(binder.Shape.BoundBox.XMax, 30)

        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.BooleanFuse = self.Doc.addObject("PartDesign::Boolean", "BooleanFuse")
        self.Body.addObject(self.BooleanFuse)
        self.assertFalse(self.BooleanFuse.UseLegacyBodyPlacement)
        self.BooleanFuse.setObjects([binder])
        self.BooleanFuse.Type = 0
        self.Doc.recompute()

        self.assertAlmostEqual(self.Body.Shape.BoundBox.XMin, 20)
        self.assertAlmostEqual(self.Body.Shape.BoundBox.XMax, 30)

    def testBooleanLegacyPlacementKeepsOldFirstFeatureBehavior(self):
        box = self.Doc.addObject("Part::Box", "Box")
        box.Length = 10
        box.Width = 10
        box.Height = 10
        box.Placement.Base = App.Vector(20, 0, 0)

        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.BooleanFuse = self.Doc.addObject("PartDesign::Boolean", "BooleanFuse")
        self.Body.addObject(self.BooleanFuse)
        self.BooleanFuse.UseLegacyBodyPlacement = True
        self.BooleanFuse.setObjects([box])
        self.BooleanFuse.Type = 0
        self.Doc.recompute()

        self.assertAlmostEqual(self.Body.Shape.BoundBox.XMin, 20)
        self.assertAlmostEqual(self.Body.Shape.BoundBox.XMax, 30)

    def testBooleanSelectUI(self):
        if not App.GuiUp:
            return
        # Arrange
        self.Body = self.Doc.addObject("PartDesign::Body", "Body")
        self.Box = self.Doc.addObject("PartDesign::AdditiveBox", "Box")
        self.Box.Length = 10
        self.Box.Width = 10
        self.Box.Height = 10
        self.Body.addObject(self.Box)
        self.Doc.recompute()
        self.Body001 = self.Doc.addObject("PartDesign::Body", "Body001")
        self.Box001 = self.Doc.addObject("PartDesign::AdditiveBox", "Box001")
        self.Box001.Length = 10
        self.Box001.Width = 10
        self.Box001.Height = 10
        self.Box001.Placement.Base = App.Vector(-5, 0, 0)
        self.Body001.addObject(self.Box001)
        self.Body002 = self.Doc.addObject("PartDesign::Body", "Body002")
        self.BooleanFuse = self.Doc.addObject("PartDesign::Boolean", "BooleanFuse")
        self.BooleanFuse.Group = [self.Body, self.Body001]
        self.BooleanFuse.ViewObject.Display = (
            "Result"  # TODO:  This is a required redundancy or it doesn't init right
        )
        self.Body002.addObject(self.BooleanFuse)
        self.Doc.recompute()
        # Act
        App.Gui.Selection.addSelection("", self.Body002.Name, "Face2")
        App.Gui.Selection.addSelection("", self.Body002.Name, "Face6")
        App.Gui.Selection.addSelection("", self.Body002.Name, "Face10")
        App.Gui.Selection.addSelection("", self.Body002.Name, "Face3")
        App.Gui.Selection.addSelection("", self.Body002.Name, "Face7")
        App.Gui.Selection.addSelection("", self.Body002.Name, "Face11")
        App.Gui.Selection.addSelection("", "Body002", "Face14")
        App.Gui.updateGui()
        # Assert
        self.assertEqual(len(App.Gui.Selection.getSelectionEx("", 0)[0].SubElementNames), 7)
        self.assertEqual(
            App.Gui.Selection.getSelectionEx("", 0)[0].SubElementNames[0][-8:],
            ",F.Face2",
        )
        # Ideally we would be able to check and see the selection color set, but there is currently no way to
        # see this either from python of c++ without either tapping into the coin GL renderer or writing a new
        # test renderer.  Prototypes of code moving in this direction would be:
        # compSel = App.Gui.Selection.getCompleteSelection()
        # selection0 = compSel[0]
        # selection00Object = selection0.Object.ViewObject
        # path = coin.SoPath()
        # foundCount = App.Gui.ActiveDocument.Box.getDetailPath("Face14.",path,False)
        # pathLength = path.getLength()
        # # path.getHead()  or path.getTail()  or path.getNode(n)
        # childCount = path.getHead().getNumChildren()
        # children = path.getHead().getChildren() # Some pivy objects support this.
        # child = children.get(0)
        # childOpt2 = path.getHead().getChild(0)  # And others support this.  And some support both.
        # rgb = App.Gui.ActiveDocument.Body002.RootNode.getChild(2).getChild(1).getChild(1).getChild(0).diffuseColor.getValues()[0].getValue()
        # # Assert the rgb color value.

    def tearDown(self):
        if hasattr(App, "KeepTestDoc") and App.KeepTestDoc:
            return
        # closing doc.
        FreeCAD.closeDocument("PartDesignTestBoolean")
