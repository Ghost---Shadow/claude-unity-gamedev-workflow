// Purpose: Marks a collider that came from its model's .blend (a COL_ object): its role (_HIT, _HURT or a plain solid) for the fight code.
// Needs: Unity 2022.3+. Put it in Assets/Scripts/KitTools/ beside ModelColliders.cs (the file name must stay BlendCollider.cs).
using UnityEngine;

namespace KitTools
{
    /// <summary>
    /// On a node whose collider came from its model's .blend (ModelColliders, Editor/BlendColliders): what it's for, read off
    /// its name (<c>_HIT</c> deals blows, <c>_HURT</c> takes them, neither a plain solid). Combat code can find a body's hitboxes by it.
    /// </summary>
    [DisallowMultipleComponent]
    public class BlendCollider : MonoBehaviour
    {
        public ColliderRole Role;
        /// <summary>Its own name in the .blend, without the shape and suffixes ("Forearm.L").</summary>
        public string Part;
    }
}
