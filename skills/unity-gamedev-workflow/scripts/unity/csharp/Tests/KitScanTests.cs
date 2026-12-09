// Purpose: EditMode tests for the kit's scanners: z-fighting, collision coverage, COL_ names and LOD names.
// Needs: Unity 2022.3+ with the Test Framework; the Runtime/*.cs files of this kit. Put it in an EditMode test folder whose
// assembly definition references the assembly the kit runtime files are in (and UnityEngine.TestRunner, nunit.framework).
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace KitTools.Tests
{
    public class KitScanTests
    {
        private readonly List<Object> _made = new List<Object>();

        [TearDown]
        public void Clean()
        {
            foreach (var o in _made) if (o != null) Object.DestroyImmediate(o);
            _made.Clear();
        }

        private MeshRenderer Quad(string name, Vector3 at, float size = 1f)
        {
            var go = new GameObject(name);
            _made.Add(go);
            go.transform.position = at;
            var mesh = new Mesh();
            _made.Add(mesh);
            mesh.vertices = new[] { new Vector3(0, 0, 0), new Vector3(size, 0, 0), new Vector3(size, 0, size), new Vector3(0, 0, size) };
            mesh.triangles = new[] { 0, 2, 1, 0, 3, 2 };   // faces up
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            return go.AddComponent<MeshRenderer>();
        }

        [Test]
        public void ZFight_TwoQuadsInOnePlane_Reported()
        {
            var a = Quad("A", Vector3.zero);
            var b = Quad("B", new Vector3(0.2f, 0.001f, 0.2f));
            var found = ZFightScan.Pairs(new List<Renderer> { a, b });
            Assert.AreEqual(1, found.Count, string.Join("\n", found));
        }

        [Test]
        public void ZFight_QuadsApart_NotReported()
        {
            var a = Quad("A", Vector3.zero);
            var b = Quad("B", new Vector3(0f, 0.05f, 0f));       // 5 cm above: not a fight
            var c = Quad("C", new Vector3(3f, 0f, 0f));          // beside it
            Assert.IsEmpty(ZFightScan.Pairs(new List<Renderer> { a, b, c }));
        }

        [Test]
        public void ZFight_TwoHalvesOfOneQuad_NotReported()
        {
            var a = Quad("A", Vector3.zero);
            Assert.IsEmpty(ZFightScan.Pairs(new List<Renderer> { a }));
        }

        [Test]
        public void Collision_ReachableWithoutCollider_Listed_AndCoveredOneNot()
        {
            var bare = Quad("Bare", Vector3.zero, 2f);
            var walkable = new Bounds(Vector3.zero, new Vector3(20, 4, 20));
            var lines = CollisionScan.Missing(new List<Renderer> { bare }, new List<Collider>(), walkable);
            Assert.AreEqual(1, lines.Count);
            var box = new GameObject("Solid");
            _made.Add(box);
            box.transform.position = new Vector3(1, 0, 1);
            var col = box.AddComponent<BoxCollider>();
            col.size = new Vector3(4, 4, 4);
            Physics.SyncTransforms();
            Assert.IsEmpty(CollisionScan.Missing(new List<Renderer> { bare }, new List<Collider> { col }, walkable));
        }

        [TestCase("COL_Box_Body", ColliderShape.Box, "Body", ColliderRole.Solid, false)]
        [TestCase("COL_Capsule_Arm.L_HIT", ColliderShape.Capsule, "Arm.L", ColliderRole.Hit, false)]
        [TestCase("col_sphere_Head_HURT_TRIG", ColliderShape.Sphere, "Head", ColliderRole.Hurt, true)]
        [TestCase("COL_Mesh_Floor.001", ColliderShape.Mesh, "Floor", ColliderRole.Solid, false)]
        public void ColliderNames_Parse(string name, ColliderShape shape, string part, ColliderRole role, bool trigger)
        {
            Assert.IsTrue(ModelColliders.TryParse(name, out var p));
            Assert.AreEqual(shape, p.Shape);
            Assert.AreEqual(part, p.Part);
            Assert.AreEqual(role, p.Role);
            Assert.AreEqual(trigger, p.Trigger);
        }

        [TestCase("Body")]
        [TestCase("COL_Box")]
        [TestCase("COL_Cone_Body")]
        [TestCase("COL_1_Body")]
        public void ColliderNames_Rejected(string name) => Assert.IsFalse(ModelColliders.TryParse(name, out _));

        [Test]
        public void ColliderName_RoundTrips() =>
            Assert.AreEqual("COL_Capsule_Arm_HIT_TRIG", ModelColliders.Name(ColliderShape.Capsule, "Arm", ColliderRole.Hit, true));

        [TestCase("Body_LOD1", 1)]
        [TestCase("Body_LOD2", 2)]
        [TestCase("Body", 0)]
        [TestCase("Body_LOD", 0)]
        [TestCase("Body_LODx", 0)]
        public void LodNames(string name, int level) => Assert.AreEqual(level, ModelLods.LevelOf(name));

        [Test]
        public void LodHeights_Fall_AndOnlyPropsAreCut()
        {
            var h = ModelLods.LevelHeights(2f, false);
            Assert.Greater(h[0], h[1]);
            Assert.AreEqual(0f, h[2]);
            var p = ModelLods.LevelHeights(0.5f, true);
            Assert.Greater(p[1], p[2]);
            Assert.Greater(p[2], 0f);
        }
    }
}
