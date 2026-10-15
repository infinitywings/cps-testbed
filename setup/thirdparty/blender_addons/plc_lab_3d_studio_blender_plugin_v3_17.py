bl_info = {
    "name": "PLC-Lab 3D Studio Tools",
    "author": "MHJ-Software GmbH & Co. KG",
    "version": (3, 17), 
    "blender": (2, 80, 0),
    "location": "View3D > Sidebar > PLC-Lab 3D",
    "description": "Tools to prepare models for export. Refactored for easy skill extension.",
    "warning": "The 'Delete All Materials' and 'Delete All Collections' functions are irreversible.",
    "doc_url": "",
    "category": "Export",
}

import bpy
import math
import re

from mathutils import Matrix, Vector
from bpy_extras import view3d_utils

# --- HELPER FUNCTIONS ---
def get_all_children_recursively(obj):
    children = []
    for child in obj.children:
        children.append(child)
        children.extend(get_all_children_recursively(child))
    return children


def _circle_from_three_points(p1, p2, p3):
    """Return (center_x, center_y, radius) or None for collinear points."""
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3

    determinant = 2.0 * (
        x1 * (y2 - y3) +
        x2 * (y3 - y1) +
        x3 * (y1 - y2)
    )
    if abs(determinant) < 1.0e-12:
        return None

    length1 = x1 * x1 + y1 * y1
    length2 = x2 * x2 + y2 * y2
    length3 = x3 * x3 + y3 * y3

    center_x = (
        length1 * (y2 - y3) +
        length2 * (y3 - y1) +
        length3 * (y1 - y2)
    ) / determinant
    center_y = (
        length1 * (x3 - x2) +
        length2 * (x1 - x3) +
        length3 * (x2 - x1)
    ) / determinant
    radius = math.hypot(x1 - center_x, y1 - center_y)

    if not all(math.isfinite(value) for value in (center_x, center_y, radius)):
        return None
    return center_x, center_y, radius


def _angular_coverage(angles):
    """Return the covered fraction of a circle based on the largest angular gap."""
    if len(angles) < 2:
        return 0.0

    angles.sort()
    largest_gap = 0.0
    for index in range(1, len(angles)):
        largest_gap = max(largest_gap, angles[index] - angles[index - 1])
    largest_gap = max(largest_gap, (angles[0] + 2.0 * math.pi) - angles[-1])
    return max(0.0, 1.0 - largest_gap / (2.0 * math.pi))


def _estimate_view_facing_ring(
    view_points,
    inlier_indices,
    center_x,
    center_y,
    radius,
    maximum_view_angle_degrees=20.0,
):
    """
    Estimate the ring plane in view space and verify that it faces the viewport.

    A frontal circular ring has a plane normal that is nearly parallel to the
    view-space Z axis. Occlusion is intentionally ignored; only the current
    viewport rectangle is used to select vertices.
    """
    if len(inlier_indices) < 6 or radius <= 1.0e-12:
        return None

    ordered_indices = sorted(
        inlier_indices,
        key=lambda vertex_index: math.atan2(
            view_points[vertex_index].y - center_y,
            view_points[vertex_index].x - center_x,
        ),
    )
    ordered_points = [view_points[index] for index in ordered_indices]

    centroid = Vector((0.0, 0.0, 0.0))
    for point in ordered_points:
        centroid += point
    centroid /= len(ordered_points)

    normal = Vector((0.0, 0.0, 0.0))
    for index, current_point in enumerate(ordered_points):
        next_point = ordered_points[(index + 1) % len(ordered_points)]
        normal += (current_point - centroid).cross(next_point - centroid)

    if normal.length <= 1.0e-12:
        return None
    normal.normalize()

    facing = abs(normal.z)
    minimum_facing = math.cos(math.radians(maximum_view_angle_degrees))
    if facing < minimum_facing:
        return None

    squared_distance_sum = 0.0
    maximum_distance = 0.0
    for point in ordered_points:
        distance = abs(normal.dot(point - centroid))
        squared_distance_sum += distance * distance
        maximum_distance = max(maximum_distance, distance)

    rms_distance = math.sqrt(squared_distance_sum / len(ordered_points))
    maximum_allowed_rms = max(radius * 0.060, 1.0e-8)
    maximum_allowed_distance = max(radius * 0.16, 3.0e-8)
    if rms_distance > maximum_allowed_rms or maximum_distance > maximum_allowed_distance:
        return None

    view_angle_degrees = math.degrees(math.acos(max(-1.0, min(1.0, facing))))
    return {
        "facing": facing,
        "view_angle_degrees": view_angle_degrees,
        "planarity_error": rms_distance / radius,
        "normal_view": normal.copy(),
        "centroid_view": centroid.copy(),
        "maximum_view_z": max(point.z for point in ordered_points),
    }


def _find_front_facing_ring_component(
    adjacency,
    projected_points,
    view_points,
    radial_inlier_indices,
    center_x,
    center_y,
    radius,
    radial_tolerance,
):
    """
    Split radial inliers into actual mesh rings and return the best frontal ring.

    A cylindrical part can contain several rings behind one another. From a
    frontal view they project to almost the same circle. Edges that primarily
    run along view depth are therefore not used to connect components. Hidden
    vertices are still allowed; only topology and viewport projection matter.
    """
    if len(radial_inlier_indices) < 6:
        return None

    inlier_set = set(radial_inlier_indices)
    visited = set()
    components = []

    # An edge with almost no movement in the image but a clear change in depth
    # normally connects two circular cross-sections along a cylinder. It must
    # not merge those cross-sections into one non-planar candidate.
    minimum_image_movement = max(radial_tolerance * 2.0, radius * 0.006)
    minimum_depth_movement = max(radial_tolerance * 2.0, radius * 0.012)

    for start_index in radial_inlier_indices:
        if start_index in visited:
            continue

        stack = [start_index]
        visited.add(start_index)
        component = []

        while stack:
            current_index = stack.pop()
            component.append(current_index)
            current_2d = projected_points[current_index]
            current_view = view_points[current_index]

            for neighbor_index in adjacency[current_index]:
                if neighbor_index not in inlier_set or neighbor_index in visited:
                    continue

                neighbor_2d = projected_points[neighbor_index]
                neighbor_view = view_points[neighbor_index]
                image_movement = math.hypot(
                    neighbor_2d[0] - current_2d[0],
                    neighbor_2d[1] - current_2d[1],
                )
                depth_movement = abs(neighbor_view.z - current_view.z)

                if (
                    image_movement <= minimum_image_movement and
                    depth_movement > minimum_depth_movement
                ):
                    continue

                visited.add(neighbor_index)
                stack.append(neighbor_index)

        if len(component) >= 6:
            components.append(component)

    best_component = None
    best_score = -math.inf

    for component in components:
        angles = [
            math.atan2(
                projected_points[index][1] - center_y,
                projected_points[index][0] - center_x,
            )
            for index in component
        ]
        coverage = _angular_coverage(angles)
        if coverage < 0.50:
            continue

        orientation = _estimate_view_facing_ring(
            view_points,
            component,
            center_x,
            center_y,
            radius,
        )
        if orientation is None:
            continue

        error_sum = 0.0
        for index in component:
            point_x, point_y = projected_points[index]
            error_sum += abs(math.hypot(
                point_x - center_x,
                point_y - center_y,
            ) - radius)

        normalized_error = (error_sum / len(component)) / radial_tolerance
        score = (
            len(component) * (1.0 + coverage) +
            orientation["facing"] * len(component) * 0.5 -
            normalized_error * len(component) * 0.4 -
            orientation["planarity_error"] * len(component) * 1.5
        )

        if score > best_score:
            best_score = score
            best_component = {
                "indices": component,
                "coverage": coverage,
                "orientation": orientation,
                "error_sum": error_sum,
            }

    return best_component


def _find_best_projected_circle(
    mesh,
    projected_points,
    projected_origin,
    visible_vertex_indices,
    view_points,
):
    """
    Detect a circular vertex ring inside the current viewport rectangle.

    Only vertices whose projected screen position lies inside the visible 3D
    viewport are considered. Hidden/occluded vertices are deliberately retained.
    Candidates must also describe a planar ring facing the viewport camera.
    """
    if len(visible_vertex_indices) < 6:
        return None

    visible_vertex_set = set(visible_vertex_indices)
    visible_projected_points = [
        projected_points[index]
        for index in visible_vertex_indices
    ]

    min_x = min(point[0] for point in visible_projected_points)
    max_x = max(point[0] for point in visible_projected_points)
    min_y = min(point[1] for point in visible_projected_points)
    max_y = max(point[1] for point in visible_projected_points)
    diagonal = math.hypot(max_x - min_x, max_y - min_y)
    if diagonal <= 1.0e-9:
        return None

    minimum_radius = diagonal * 0.005
    maximum_radius = diagonal * 2.0
    candidate_quantization = max(diagonal * 0.001, 1.0e-8)

    adjacency = [set() for _ in mesh.vertices]
    for edge in mesh.edges:
        first, second = edge.vertices
        if first in visible_vertex_set and second in visible_vertex_set:
            adjacency[first].add(second)
            adjacency[second].add(first)

    candidate_buckets = {}

    def add_candidate(circle):
        if circle is None:
            return
        center_x, center_y, radius = circle
        if radius < minimum_radius or radius > maximum_radius:
            return
        if center_x < min_x - diagonal or center_x > max_x + diagonal:
            return
        if center_y < min_y - diagonal or center_y > max_y + diagonal:
            return

        key = (
            round(center_x / candidate_quantization),
            round(center_y / candidate_quantization),
            round(radius / candidate_quantization),
        )
        bucket = candidate_buckets.get(key)
        if bucket is None:
            candidate_buckets[key] = [center_x, center_y, radius, 1]
        else:
            bucket[0] += center_x
            bucket[1] += center_y
            bucket[2] += radius
            bucket[3] += 1

    # Use only topology whose vertices lie inside the current viewport rectangle.
    maximum_center_vertices = 25000
    vertex_step = max(
        1,
        math.ceil(len(visible_vertex_indices) / maximum_center_vertices),
    )
    maximum_triplets = 350000
    triplet_count = 0

    for vertex_index in visible_vertex_indices[::vertex_step]:
        neighbors = list(adjacency[vertex_index])
        if len(neighbors) < 2:
            continue

        center_point = projected_points[vertex_index]
        neighbors.sort(
            key=lambda neighbor_index: (
                projected_points[neighbor_index][0] - center_point[0]
            ) ** 2 + (
                projected_points[neighbor_index][1] - center_point[1]
            ) ** 2
        )
        neighbors = neighbors[:10]

        stop_search = False
        for first_index in range(len(neighbors) - 1):
            for second_index in range(first_index + 1, len(neighbors)):
                add_candidate(_circle_from_three_points(
                    projected_points[neighbors[first_index]],
                    center_point,
                    projected_points[neighbors[second_index]],
                ))
                triplet_count += 1
                if triplet_count >= maximum_triplets:
                    stop_search = True
                    break
            if stop_search:
                break
        if stop_search:
            break

    # CAD N-gons can directly describe circular caps. Use only vertices that are
    # inside the current viewport; vertices outside the screen cannot vote.
    for polygon in mesh.polygons:
        polygon_vertices = [
            vertex_index
            for vertex_index in polygon.vertices
            if vertex_index in visible_vertex_set
        ]
        vertex_count = len(polygon_vertices)
        if vertex_count < 6:
            continue

        sample_count = min(vertex_count, 12)
        sample_step = max(1, vertex_count // sample_count)
        sampled = polygon_vertices[::sample_step][:sample_count]
        if len(sampled) >= 6:
            third = len(sampled) // 3
            for offset in range(min(third, 4)):
                add_candidate(_circle_from_three_points(
                    projected_points[sampled[offset]],
                    projected_points[sampled[(offset + third) % len(sampled)]],
                    projected_points[sampled[(offset + 2 * third) % len(sampled)]],
                ))

    if not candidate_buckets:
        return None

    # Keep every viewport vertex here. Several circular edge loops can project
    # onto the same screen positions (for example the front and back of a
    # cylinder). Removing projected duplicates would mix or discard those loops
    # and make the subsequent topology separation unreliable.
    scoring_points = [
        (
            vertex_index,
            projected_points[vertex_index][0],
            projected_points[vertex_index][1],
        )
        for vertex_index in visible_vertex_indices
    ]

    strongest_buckets = sorted(
        candidate_buckets.values(),
        key=lambda bucket: bucket[3],
        reverse=True,
    )[:180]

    best_result = None
    best_score = -math.inf

    for sum_x, sum_y, sum_radius, votes in strongest_buckets:
        if votes < 2:
            continue

        center_x = sum_x / votes
        center_y = sum_y / votes
        radius = sum_radius / votes
        tolerance = max(diagonal * 0.00075, radius * 0.0125)

        radial_inlier_indices = []
        for vertex_index, point_x, point_y in scoring_points:
            distance = math.hypot(point_x - center_x, point_y - center_y)
            if abs(distance - radius) <= tolerance:
                radial_inlier_indices.append(vertex_index)

        ring_component = _find_front_facing_ring_component(
            adjacency,
            projected_points,
            view_points,
            radial_inlier_indices,
            center_x,
            center_y,
            radius,
            tolerance,
        )
        if ring_component is None:
            continue

        inlier_indices = ring_component["indices"]
        inlier_count = len(inlier_indices)
        coverage = ring_component["coverage"]
        orientation = ring_component["orientation"]
        error_sum = ring_component["error_sum"]

        normalized_error = (error_sum / inlier_count) / tolerance
        origin_distance = math.hypot(
            center_x - projected_origin[0],
            center_y - projected_origin[1],
        ) / diagonal

        # Support and angular coverage dominate. Better frontal alignment is a
        # meaningful tie-breaker. Distance to the previous origin remains weak.
        score = (
            inlier_count * (1.0 + coverage) +
            votes * 2.5 +
            orientation["facing"] * inlier_count * 0.35 -
            normalized_error * inlier_count * 0.5 -
            orientation["planarity_error"] * inlier_count * 2.0 -
            origin_distance * 0.25
        )

        if score > best_score:
            best_score = score
            best_result = {
                "center_x": center_x,
                "center_y": center_y,
                "radius": radius,
                "inliers": inlier_count,
                "coverage": coverage,
                "votes": votes,
                "view_angle_degrees": orientation["view_angle_degrees"],
                "normal_view": orientation["normal_view"].copy(),
                "centroid_view": orientation["centroid_view"].copy(),
                "ring_center_view_z": orientation["centroid_view"].z,
                "ring_surface_view_z": orientation["maximum_view_z"],
                "visible_vertices": len(visible_vertex_indices),
            }

    return best_result

def _get_local_axis_from_view_normal(obj, normal_view, inverse_view_matrix):
    """Return X, Y or Z for the local object axis closest to the ring normal."""
    normal_world = inverse_view_matrix.to_3x3() @ normal_view
    if normal_world.length <= 1.0e-12:
        return None
    normal_world.normalize()

    # Plane normals transform with the inverse transpose from local to world.
    # Therefore the inverse operation for classification is M^T * n_world.
    local_normal = obj.matrix_world.to_3x3().transposed() @ normal_world
    if local_normal.length <= 1.0e-12:
        return None
    local_normal.normalize()

    components = (
        ("X", abs(local_normal.x)),
        ("Y", abs(local_normal.y)),
        ("Z", abs(local_normal.z)),
    )
    return max(components, key=lambda item: item[1])[0]


def _replace_joint_axis_prefix(obj, local_axis):
    """Replace any existing --Joint {...}-- tag and prepend the detected axis."""
    cleaned_name = re.sub(r"--Joint\s*\{[^}]*\}--", "", obj.name)
    obj.name = f"--Joint {{{local_axis}}}--{cleaned_name}"


def _extract_joint_axis(object_name):
    """Return X, Y or Z from a --Joint {...}-- prefix, otherwise None."""
    match = re.search(r"--Joint\s*\{([XYZ])\}--", object_name, re.IGNORECASE)
    return match.group(1).upper() if match else None


def _axis_vector(local_axis):
    """Return the positive unit vector for a local X, Y or Z axis."""
    if local_axis == "X":
        return Vector((1.0, 0.0, 0.0))
    if local_axis == "Y":
        return Vector((0.0, 1.0, 0.0))
    if local_axis == "Z":
        return Vector((0.0, 0.0, 1.0))
    return None


def _evaluated_local_bounds(obj, depsgraph):
    """Return local-space minimum, maximum and dimensions including modifiers."""
    evaluated_obj = obj.evaluated_get(depsgraph)
    evaluated_mesh = evaluated_obj.to_mesh()
    if evaluated_mesh is None or len(evaluated_mesh.vertices) == 0:
        if evaluated_mesh is not None:
            evaluated_obj.to_mesh_clear()
        return None

    try:
        minimum = evaluated_mesh.vertices[0].co.copy()
        maximum = evaluated_mesh.vertices[0].co.copy()
        for vertex in evaluated_mesh.vertices:
            coordinate = vertex.co
            minimum.x = min(minimum.x, coordinate.x)
            minimum.y = min(minimum.y, coordinate.y)
            minimum.z = min(minimum.z, coordinate.z)
            maximum.x = max(maximum.x, coordinate.x)
            maximum.y = max(maximum.y, coordinate.y)
            maximum.z = max(maximum.z, coordinate.z)
        return minimum, maximum, maximum - minimum
    finally:
        evaluated_obj.to_mesh_clear()


def _srgb_channel_to_linear(value):
    """Convert one sRGB channel in the range 0..1 to Blender linear RGB."""
    if value <= 0.04045:
        return value / 12.92
    return ((value + 0.055) / 1.055) ** 2.4


def _get_or_create_tcp_material():
    """Return the TCP material, creating it with #006DE7FF if necessary."""
    material_name = "pl3s_TCP_Alu_Color"
    material = bpy.data.materials.get(material_name)
    if material is not None:
        return material

    material = bpy.data.materials.new(name=material_name)

    # #006DE7FF expressed as linear RGB, as required by Blender's color API.
    srgb = (0.0 / 255.0, 109.0 / 255.0, 231.0 / 255.0)
    linear_rgba = (
        _srgb_channel_to_linear(srgb[0]),
        _srgb_channel_to_linear(srgb[1]),
        _srgb_channel_to_linear(srgb[2]),
        1.0,
    )
    material.diffuse_color = linear_rgba
    material.use_nodes = True

    if material.node_tree is not None:
        principled = next(
            (
                node for node in material.node_tree.nodes
                if node.type == 'BSDF_PRINCIPLED'
            ),
            None,
        )
        if principled is not None:
            base_color_input = principled.inputs.get("Base Color")
            if base_color_input is not None:
                base_color_input.default_value = linear_rgba
            alpha_input = principled.inputs.get("Alpha")
            if alpha_input is not None:
                alpha_input.default_value = 1.0

    return material



def _get_or_create_robotpos_material():
    """Return the RobotPos material, creating it as bright yellow if necessary."""
    material_name = "pl3s_Alu_RobotPos"
    material = bpy.data.materials.get(material_name)
    if material is not None:
        return material

    material = bpy.data.materials.new(name=material_name)

    # Standard yellow #FFFF00FF, converted from sRGB to Blender linear RGB.
    linear_rgba = (
        _srgb_channel_to_linear(1.0),
        _srgb_channel_to_linear(1.0),
        _srgb_channel_to_linear(0.0),
        1.0,
    )
    material.diffuse_color = linear_rgba
    material.use_nodes = True

    if material.node_tree is not None:
        principled = next(
            (
                node for node in material.node_tree.nodes
                if node.type == 'BSDF_PRINCIPLED'
            ),
            None,
        )
        if principled is not None:
            base_color_input = principled.inputs.get("Base Color")
            if base_color_input is not None:
                base_color_input.default_value = linear_rgba
            alpha_input = principled.inputs.get("Alpha")
            if alpha_input is not None:
                alpha_input.default_value = 1.0

    return material


def _extract_tcp_axis(object_name):
    """Return X, Y or Z from a TCP object name such as '{TCP} {x}Name'."""
    match = re.search(r"\{tcp\}\s*\{([XYZxyz])(?:[+-])?\}", object_name, re.IGNORECASE)
    if match is None:
        return None
    return match.group(1).upper()


def _find_robot_kinematics_ancestor(obj):
    """Return the nearest parent whose name contains '{RobotKinematicsV2}'."""
    current = obj.parent
    while current is not None:
        if "{RobotKinematicsV2}" in current.name:
            return current
        current = current.parent
    return None


def _cone_radial_axes(local_axis):
    """Return two local unit vectors spanning the plane perpendicular to an axis."""
    if local_axis == 'X':
        return Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0))
    if local_axis == 'Y':
        return Vector((0.0, 0.0, 1.0)), Vector((1.0, 0.0, 0.0))
    if local_axis == 'Z':
        return Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0))
    return None, None


def _create_robotpos_cone(context, tcp_obj, robot_kinematics_obj, local_axis):
    """
    Duplicate the selected TCP object and turn the duplicate into a square pyramid.

    The largest actual TCP side becomes the side length of an intermediate cube.
    The cube face furthest along the positive TCP axis is collapsed to one point,
    producing a cone-like square pyramid. The base starts 1 cm beyond the actual
    positive TCP mesh surface. The new object is parented directly to the nearest
    RobotKinematicsV2 ancestor.

    The TCP rotation is retained as an object transform. It is deliberately not
    applied or reset after duplication.
    """
    axis_vector_local = _axis_vector(local_axis)
    radial_u_local, radial_v_local = _cone_radial_axes(local_axis)
    if axis_vector_local is None or radial_u_local is None or radial_v_local is None:
        raise ValueError("The TCP axis must be X, Y or Z.")

    depsgraph = context.evaluated_depsgraph_get()
    evaluated_tcp = tcp_obj.evaluated_get(depsgraph)
    evaluated_mesh = None

    # The generated object keeps the TCP orientation as a real object rotation.
    # Scale is excluded because the new geometry is created in final dimensions.
    tcp_world_rotation = tcp_obj.matrix_world.to_quaternion()
    axis_world = tcp_world_rotation @ axis_vector_local
    radial_u_world = tcp_world_rotation @ radial_u_local
    radial_v_world = tcp_world_rotation @ radial_v_local

    if axis_world.length <= 1.0e-12:
        raise ValueError("The TCP axis has a zero-length world direction.")
    if radial_u_world.length <= 1.0e-12 or radial_v_world.length <= 1.0e-12:
        raise ValueError("The TCP radial directions could not be determined.")

    axis_world.normalize()

    # Rebuild an orthonormal radial basis around the TCP axis. This also avoids
    # distortion when a parent uses non-uniform scale.
    radial_u_world -= axis_world * axis_world.dot(radial_u_world)
    if radial_u_world.length <= 1.0e-12:
        radial_u_world = radial_v_world.cross(axis_world)
    if radial_u_world.length <= 1.0e-12:
        raise ValueError("The first TCP radial direction could not be determined.")
    radial_u_world.normalize()

    radial_v_world = axis_world.cross(radial_u_world)
    if radial_v_world.length <= 1.0e-12:
        raise ValueError("The second TCP radial direction could not be determined.")
    radial_v_world.normalize()

    tcp_origin_world = tcp_obj.matrix_world.translation.copy()

    try:
        evaluated_mesh = evaluated_tcp.to_mesh()
        if evaluated_mesh is None or not evaluated_mesh.vertices:
            raise ValueError("The selected TCP mesh has no usable evaluated vertices.")

        world_vertices = [
            evaluated_tcp.matrix_world @ vertex.co
            for vertex in evaluated_mesh.vertices
        ]

        def projection_extent(direction):
            values = [vertex.dot(direction) for vertex in world_vertices]
            return min(values), max(values), max(values) - min(values)

        _, axis_max, axis_extent = projection_extent(axis_world)
        _, _, radial_u_extent = projection_extent(radial_u_world)
        _, _, radial_v_extent = projection_extent(radial_v_world)

        side_world = max(axis_extent, radial_u_extent, radial_v_extent)
        if side_world <= 1.0e-9:
            raise ValueError("The selected TCP object has no usable size.")

        positive_surface_distance = axis_max - tcp_origin_world.dot(axis_world)
    finally:
        if evaluated_mesh is not None:
            evaluated_tcp.to_mesh_clear()

    unit_scale = context.scene.unit_settings.scale_length
    if unit_scale <= 1.0e-12:
        unit_scale = 1.0
    gap_world = 0.01 / unit_scale

    # The near square face starts 1 cm beyond the real TCP surface. The opposite
    # cube face is collapsed to the tip, one cube side further along the TCP axis.
    base_center_world = (
        tcp_origin_world
        + axis_world * (positive_surface_distance + gap_world)
    )
    tip_world = base_center_world + axis_world * side_world
    half_side = side_world * 0.5

    # Build the pyramid in the duplicated object's own local coordinate system.
    # Its tip is the local origin, so the TCP rotation remains in the object
    # transform instead of being baked into the mesh.
    base_center_local = -axis_vector_local * side_world
    mesh_vertices = [
        tuple(base_center_local - radial_u_local * half_side - radial_v_local * half_side),
        tuple(base_center_local + radial_u_local * half_side - radial_v_local * half_side),
        tuple(base_center_local + radial_u_local * half_side + radial_v_local * half_side),
        tuple(base_center_local - radial_u_local * half_side + radial_v_local * half_side),
        (0.0, 0.0, 0.0),
    ]

    # Four triangular sides and one square base. This is the stable topology that
    # results from scaling the cube's outer face to zero.
    mesh_faces = [
        (0, 1, 4),
        (1, 2, 4),
        (2, 3, 4),
        (3, 0, 4),
        (3, 2, 1, 0),
    ]

    mesh = bpy.data.meshes.new("RobotPos1_Mesh")
    mesh.from_pydata(mesh_vertices, [], mesh_faces)
    mesh.validate()
    mesh.update()
    mesh.materials.append(_get_or_create_robotpos_material())

    # Duplicate the TCP object so object-level settings and custom properties are
    # retained, then replace its geometry with the new square-pyramid mesh.
    robotpos_obj = tcp_obj.copy()
    robotpos_obj.data = mesh
    robotpos_obj.name = "{RobotPos1}"

    # TCP-specific modifiers, constraints and animation must not alter the newly
    # generated RobotPos geometry.
    for modifier in list(robotpos_obj.modifiers):
        robotpos_obj.modifiers.remove(modifier)
    for constraint in list(robotpos_obj.constraints):
        robotpos_obj.constraints.remove(constraint)
    for vertex_group in list(robotpos_obj.vertex_groups):
        robotpos_obj.vertex_groups.remove(vertex_group)
    robotpos_obj.animation_data_clear()

    target_collection = (
        robot_kinematics_obj.users_collection[0]
        if robot_kinematics_obj.users_collection
        else context.collection
    )
    target_collection.objects.link(robotpos_obj)

    # Keep the TCP world orientation as a real object rotation. Reparenting is
    # performed first, then the desired world matrix is assigned. No rotation is
    # applied and no rotation value is reset to zero.
    desired_world_matrix = (
        Matrix.Translation(tip_world)
        @ tcp_world_rotation.to_matrix().to_4x4()
    )
    robotpos_obj.parent = robot_kinematics_obj
    robotpos_obj.matrix_parent_inverse = Matrix.Identity(4)
    robotpos_obj.matrix_world = desired_world_matrix

    return robotpos_obj, side_world, gap_world

def _create_tcp_extension_cube(context, joint_obj, local_axis):
    """
    Create a cuboid child extending from the joint origin along its positive axis.

    The child has local rotation 0/0/0. Its origin lies on the outer face in
    positive axis direction, while the opposite face starts at the joint origin.
    """
    depsgraph = context.evaluated_depsgraph_get()
    bounds = _evaluated_local_bounds(joint_obj, depsgraph)
    if bounds is None:
        raise ValueError("The selected Joint mesh has no usable geometry.")

    _, _, dimensions = bounds
    if min(dimensions.x, dimensions.y, dimensions.z) <= 1.0e-9:
        raise ValueError("The selected Joint object has a zero-sized dimension.")

    axis_vector = _axis_vector(local_axis)
    if axis_vector is None:
        raise ValueError("The Joint axis must be X, Y or Z.")

    axis_index = {"X": 0, "Y": 1, "Z": 2}[local_axis]
    axis_length = dimensions[axis_index]
    half_dimensions = dimensions * 0.5

    # The object's local origin is the positive outer face. Therefore the mesh
    # center is shifted half a cube length towards the selected Joint.
    mesh_center = -axis_vector * (axis_length * 0.5)
    vertices = []
    for x_sign in (-1.0, 1.0):
        for y_sign in (-1.0, 1.0):
            for z_sign in (-1.0, 1.0):
                vertices.append((
                    mesh_center.x + x_sign * half_dimensions.x,
                    mesh_center.y + y_sign * half_dimensions.y,
                    mesh_center.z + z_sign * half_dimensions.z,
                ))

    faces = [
        (0, 1, 3, 2),
        (4, 6, 7, 5),
        (0, 4, 5, 1),
        (2, 3, 7, 6),
        (0, 2, 6, 4),
        (1, 5, 7, 3),
    ]

    mesh_name = f"TCP_Extension_{joint_obj.name}"
    mesh = bpy.data.meshes.new(mesh_name)
    mesh.from_pydata(vertices, [], faces)
    mesh.validate()
    mesh.update()

    # Assign the dedicated TCP material. Existing materials with this exact
    # name are reused; otherwise the material is created with #006DE7FF.
    mesh.materials.append(_get_or_create_tcp_material())

    # The TCP object name must not inherit the Joint prefix.
    base_name = re.sub(r"--Joint\s*\{[^}]*\}--", "", joint_obj.name)
    tcp_obj = bpy.data.objects.new(
        f"{{TCP}} {{{local_axis.lower()}}}{base_name}",
        mesh,
    )

    target_collection = (
        joint_obj.users_collection[0]
        if joint_obj.users_collection
        else context.collection
    )
    target_collection.objects.link(tcp_obj)

    tcp_obj.parent = joint_obj
    tcp_obj.matrix_parent_inverse = Matrix.Identity(4)
    tcp_obj.location = axis_vector * axis_length
    tcp_obj.rotation_mode = 'XYZ'
    tcp_obj.rotation_euler = (0.0, 0.0, 0.0)
    tcp_obj.scale = (1.0, 1.0, 1.0)

    return tcp_obj


def _move_mesh_origin_to_world_position(obj, world_position):
    """Move a mesh origin without changing visible geometry or child positions."""
    descendants = get_all_children_recursively(obj)
    descendant_world_matrices = {
        descendant: descendant.matrix_world.copy()
        for descendant in descendants
    }

    if obj.data.users > 1:
        obj.data = obj.data.copy()

    old_world_matrix = obj.matrix_world.copy()
    new_world_matrix = old_world_matrix.copy()
    new_world_matrix.translation = world_position
    mesh_transform = new_world_matrix.inverted_safe() @ old_world_matrix

    try:
        obj.data.transform(mesh_transform, shape_keys=True)
    except TypeError:
        # Compatibility fallback for older Blender API versions.
        obj.data.transform(mesh_transform)

    obj.matrix_world = new_world_matrix
    obj.data.update()

    # Changing a parent's origin changes its transform matrix. Restore every
    # descendant in hierarchy order so no child visibly moves.
    for descendant in descendants:
        descendant.matrix_world = descendant_world_matrices[descendant]

# (Die Abschnitte SKILL-DEFINITIONEN, OPERATOR-BASISKLASSEN und DYNAMISCHE OPERATOR-ERSTELLUNG bleiben unverändert)
# =============================================================================
# === ZENTRALISIERTE SKILL-DEFINITIONEN =======================================
# =============================================================================
SKILL_SENSORS = [
    ("lightbarrier", "{LightBarrier}", "Skill for a light barrier"),
    ("limitswitch", "{LimitSwitch}", "Skill for a limit switch"),
    ("switchorbutton", "{SwitchOrButton}", "Skill for a generic switch or button"),
    ("ultrasonicsensor", "{UltrasonicSensor}", "Skill for an ultrasonic sensor"),
    ("weightsensor", "{WeightSensor}", "Skill for a weight sensor"),
    ("potentiometer", "{Potentiometer}", "Skill for a potentiometer or multi switch"),
]
SKILL_ACTUATORS = [
    ("conveyor", "{Conveyor}", "Skill for a conveyor belt"),
    ("drive_2_point", "{Drive-2-Point}", "Skill for a two-point drive"),
    ("drive_2_point_rotation", "{Drive-2-Point-Rotation}", "Skill for a two-point rotational drive"),
    ("drive_2_point_physic", "{Drive-2-Point-Physic}", "Skill for a physics-based two-point drive"),
    ("drivelink", "{DriveLink}", "Skill to link drives"),
    ("driveuniversal", "{DriveUniversal}", "Skill for a universal drive"),
    ("endlessrotation", "{EndlessRotation}", "Skill for continuous rotation"),
    ("exactposition", "{ExactPosition}", "Skill for precise positioning"),
    ("joint", "{Joint}", "Skill for a physical joint"),
    ("lamp", "{Lamp}", "Skill for a simple lamp"),
    ("linkunlink_player", "{LinkUnlinkPlayer}", "Skill to link or unlink player objects"),
    ("liquidcontainer", "{LiquidContainer}", "Skill for a container holding liquids"),
    ("magnet", "{Magnet}", "Skill for a magnet"),
    ("robotkinematics", "{RobotKinematicsV2}", "Skill for robot kinematics"),
    ("rotateonmovement", "{RotateOnMovement}", "Skill for rotation based on movement"),
    ("servodrive", "{ServoDrive}", "Skill for a servo drive"),
    ("servodrive_rotation", "{ServoDrive-Rotation}", "Skill for a rotational servo drive"),
    ("slidingpot", "{SlidingPot}", "Skill for a sliding potentiometer"),
    ("deform", "{Deform}", "Skill for deforming an object"),
    ("keepinitrotation", "{KeepInitRotation}", "Skill to keep the initial rotation"),
    ("scalesize", "{ScaleSize}", "Skill for scaling a object"),
    ("simplecar", "{SimpleCar}", "Skill for a simple car"),
]
SKILL_OTHER = [
    ("label_3d", "{3D-Label}", "Skill for a 3D label"),
    ("collider", "{Collider}", "Skill to define a collider"),
    ("creator", "{Creator}", "Skill for an object creator"),
    ("destroyer", "{Destroyer}", "Skill for an object destroyer"),
    ("hide", "{Hide}", "Skill to hide an object"),
    ("moveablelight", "{MoveableLight}", "Skill for a moveable light source"),
    ("objecthelper", "{ObjectHelper}", "Skill for an object helper"),
    ("playaudio", "{PlayAudio}", "Skill to play an audio file"),
    ("player", "{Player}", "Skill to define the player object"),
    ("scenelight", "{SceneLight}", "Skill for a static scene light"),
    ("tools", "{Tools}", "Skill for tools (calc objects)"),
    ("sprayhead", "{SprayHead}", "Skill for a spray head to paint objects"),
    ("colorswitcher", "{ColorSwitcher}", "Skill to change the color of an object"),
    ("pusher", "{Pusher}", "Skill to move a object that have a pushable skill"),
    ("pushable", "{Pushable}", "Skill to mark a object as pushable"),
]
SKILL_MODIFIERS_LIGHTS = [
    ("white", "{WHITE}", "Set indication light color to white"),
    ("green", "{GREEN}", "Set indication light color to green"),
    ("red", "{RED}", "Set indication light color to red"),
    ("gray", "{GRAY}", "Set indication light color to gray"),
    ("blue", "{BLUE}", "Set indication light color to blue"),
    ("yellow", "{YELLOW}", "Set indication light color to yellow"),
]
SKILL_MODIFIERS_BUTTONS = [
    ("nc", "{NC}", "Normally Closed"),
    ("emergency", "{emergency}", "Switch is an Emergency Stop"),
    ("main", "{main}", "Main Switch"),
    ("rotate", "{rotate}", "Toggle Switch"),
    ("switch", "{switch}", "Button/Switch"),
]
SKILL_MODIFIERS_AXIS = [
    ("x", "{X}", "Reference X axis"), ("y", "{Y}", "Reference Y axis"), ("z", "{Z}", "Reference Z axis"),
    ("neg_x", "{-X}", "Reference negative X axis"), ("neg_y", "{-Y}", "Reference negative Y axis"), ("neg_z", "{-Z}", "Reference negative Z axis"),
]
SKILL_MODIFIERS_OTHER = [
    ("mesh", "{mesh}", "Use a mesh collider"),
    ("inductive", "{inductive}", "Change LimitSwitch behavior to inductive"),
    ("capacitive", "{capacitive}", "Change LimitSwitch behavior to capacitive"),
    ("optical", "{optical}", "Change LimitSwitch behavior to optical"),
	

]
# =============================================================================
# === OPERATOR-BASISKLASSEN UND ERSTELLUNG ====================================
# =============================================================================
class PLCLAB_OT_add_skill_base(bpy.types.Operator):
    bl_label = "Add Skill Base"
    bl_options = {'REGISTER', 'UNDO'}
    skill_string: bpy.props.StringProperty()
    @classmethod
    def poll(cls, context): return context.selected_objects
    def execute(self, context): raise NotImplementedError()
class PLCLAB_OT_add_standard_skill(PLCLAB_OT_add_skill_base):
    bl_idname = "plclab.add_standard_skill"
    bl_label = "Add Standard Skill"
    def execute(self, context):
        count = 0
        for obj in context.selected_objects:
            if self.skill_string not in obj.name:
                obj.name += self.skill_string
                count += 1
        self.report({'INFO'}, f"Added skill '{self.skill_string}' to {count} objects.")
        return {'FINISHED'}
COLOR_TAGS_TO_REMOVE = [item[1] for item in SKILL_MODIFIERS_LIGHTS]
COLOR_REGEX = re.compile("|".join(re.escape(tag) for tag in COLOR_TAGS_TO_REMOVE))
class PLCLAB_OT_add_color_skill(PLCLAB_OT_add_skill_base):
    bl_idname = "plclab.add_color_skill"
    bl_label = "Add Color Skill"
    def execute(self, context):
        count = 0
        for obj in context.selected_objects:
            name_without_colors = COLOR_REGEX.sub("", obj.name)
            new_name = name_without_colors + self.skill_string
            if obj.name != new_name:
                obj.name = new_name
                count += 1
        self.report({'INFO'}, f"Set color skill '{self.skill_string}' on {count} objects.")
        return {'FINISHED'}
dynamically_created_classes = []
def make_invoke(skill_str):
    def invoke(self, context, event):
        self.skill_string = skill_str
        return self.execute(context)
    return invoke
def create_skill_operators(skill_definitions, base_class):
    for ident, skill, desc in skill_definitions:
        op_idname = f"plclab.add_{ident}_skill"
        op_classname = f"PLCLAB_OT_add_{ident}_skill"
        class_props = {
            "bl_idname": op_idname,
            "bl_label": skill,
            "bl_description": desc,
            "invoke": make_invoke(skill)
        }
        new_class = type(op_classname, (base_class,), class_props)
        dynamically_created_classes.append(new_class)
create_skill_operators(SKILL_SENSORS, PLCLAB_OT_add_standard_skill)
create_skill_operators(SKILL_ACTUATORS, PLCLAB_OT_add_standard_skill)
create_skill_operators(SKILL_OTHER, PLCLAB_OT_add_standard_skill)
create_skill_operators(SKILL_MODIFIERS_BUTTONS, PLCLAB_OT_add_standard_skill)
create_skill_operators(SKILL_MODIFIERS_AXIS, PLCLAB_OT_add_standard_skill)
create_skill_operators(SKILL_MODIFIERS_OTHER, PLCLAB_OT_add_standard_skill)
create_skill_operators(SKILL_MODIFIERS_LIGHTS, PLCLAB_OT_add_color_skill)

def _combined_world_bounds(objects, depsgraph):
    """Return the combined evaluated world-space bounds for geometry objects."""
    minimum = Vector((math.inf, math.inf, math.inf))
    maximum = Vector((-math.inf, -math.inf, -math.inf))
    found_point = False

    geometry_types = {'MESH', 'CURVE', 'SURFACE', 'META', 'FONT', 'ARMATURE', 'LATTICE'}
    for obj in objects:
        if obj.type not in geometry_types:
            continue

        evaluated_obj = obj.evaluated_get(depsgraph)
        bounding_box = getattr(evaluated_obj, "bound_box", None)
        if not bounding_box:
            continue

        for corner in bounding_box:
            world_point = evaluated_obj.matrix_world @ Vector(corner)
            minimum.x = min(minimum.x, world_point.x)
            minimum.y = min(minimum.y, world_point.y)
            minimum.z = min(minimum.z, world_point.z)
            maximum.x = max(maximum.x, world_point.x)
            maximum.y = max(maximum.y, world_point.y)
            maximum.z = max(maximum.z, world_point.z)
            found_point = True

    if not found_point:
        return None
    return minimum, maximum, maximum - minimum


def _hierarchy_depth(obj):
    """Return the number of parents above an object."""
    depth = 0
    current = obj.parent
    while current is not None:
        depth += 1
        current = current.parent
    return depth


def _apply_scale_preserve_children(context, obj):
    """Apply one object's scale while preserving every direct child's world matrix."""
    child_world_matrices = {
        child: child.matrix_world.copy()
        for child in obj.children
    }

    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    context.view_layer.objects.active = obj

    if not bpy.ops.object.transform_apply.poll():
        raise RuntimeError(f"Scale cannot be applied to '{obj.name}'.")

    result = bpy.ops.object.transform_apply(
        location=False,
        rotation=False,
        scale=True,
    )
    if 'FINISHED' not in result:
        raise RuntimeError(f"Scale could not be applied to '{obj.name}'.")

    for child, world_matrix in child_world_matrices.items():
        if child.name in bpy.data.objects:
            child.matrix_world = world_matrix


# =============================================================================
# === STATISCHE OPERATOREN ====================================================
# =============================================================================
class PLCLAB_OT_apply_scale_and_export_fbx(bpy.types.Operator):
    bl_idname = "plclab.apply_scale_and_export_fbx"
    bl_label = "Apply Scale & Export as FBX"
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    def _exit_edit_mode_for_all_objects(self, context):
        original_active = context.view_layer.objects.active
        selected_before = [obj for obj in context.selected_objects]

        for obj in context.view_layer.objects:
            if obj and obj.mode == 'EDIT':
                if bpy.ops.object.select_all.poll():
                    bpy.ops.object.select_all(action='DESELECT')
                obj.select_set(True)
                context.view_layer.objects.active = obj
                bpy.ops.object.mode_set(mode='OBJECT')

        if bpy.ops.object.select_all.poll():
            bpy.ops.object.select_all(action='DESELECT')
        for obj in selected_before:
            if obj and obj.name in context.view_layer.objects:
                obj.select_set(True)
        if original_active and original_active.name in context.view_layer.objects:
            context.view_layer.objects.active = original_active

    def execute(self, context):
        # Vor Export sicherstellen, dass kein Objekt im Edit-Mode ist.
        self._exit_edit_mode_for_all_objects(context)
                
        # Speichere ursprüngliche Selektion und aktives Objekt
        original_active = context.view_layer.objects.active
        original_selection = context.selected_objects[:]
        
        # Alles deselektieren
        if bpy.ops.object.select_all.poll(): 
            bpy.ops.object.select_all(action='DESELECT')
        
        # Alle relevanten Objekte selektieren für Make Single User
        for obj in context.scene.objects:
            if obj.type in {'MESH', 'EMPTY', 'CURVE', 'SURFACE', 'META', 'FONT', 'ARMATURE', 'LATTICE', 'LIGHT', 'CAMERA'}:
                obj.select_set(True)
        
        # Make Single User für Object und Data (entspricht Object->Relations->Make Single-user->Object and Data)
        if context.selected_objects:
            bpy.ops.object.make_single_user(type='SELECTED_OBJECTS', object=True, obdata=True, material=False, animation=False)
        
        # Scale anwenden
        if context.selected_objects: 
            bpy.ops.object.transform_apply(scale=True, location=False, rotation=False)
        
        # Ursprüngliche Selektion wiederherstellen
        if bpy.ops.object.select_all.poll(): 
            bpy.ops.object.select_all(action='DESELECT')
        for obj in original_selection: 
            obj.select_set(True)
        context.view_layer.objects.active = original_active
        
        # FBX Export
        if not self.filepath.lower().endswith(".fbx"): 
            self.filepath += ".fbx"
        bpy.ops.export_scene.fbx(filepath=self.filepath, apply_scale_options='FBX_SCALE_UNITS', use_selection=False, object_types={'ARMATURE', 'CAMERA', 'EMPTY', 'LIGHT', 'MESH', 'OTHER'}, use_mesh_modifiers=True, bake_anim=False)
        self.report({'INFO'}, f"Scene successfully exported to: {self.filepath}")
        return {'FINISHED'}
    def invoke(self, context, event):
        blend_file_name = bpy.path.basename(context.blend_data.filepath)
        self.filepath = blend_file_name.replace(".blend", ".fbx") if blend_file_name else "export.fbx"
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

class PLCLAB_OT_try_find_axis_origin(bpy.types.Operator):
    bl_idname = "plclab.try_find_axis_origin"
    bl_label = "Try Find Origin of Axis"
    bl_description = (
        "Detect a front-facing circular vertex ring inside the current 3D "
        "viewport and move the object origin onto the detected rotation axis"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'VIEW_3D'

    def execute(self, context):
        selected_objects = list(context.selected_objects)
        if len(selected_objects) != 1:
            self.report({'ERROR'}, "Select exactly one object.")
            return {'CANCELLED'}

        obj = selected_objects[0]
        if obj.type != 'MESH':
            self.report({'ERROR'}, "The selected object must be a mesh object.")
            return {'CANCELLED'}
        if obj.mode != 'OBJECT':
            self.report({'ERROR'}, "Switch the selected object to Object Mode first.")
            return {'CANCELLED'}
        region_3d = context.region_data
        if region_3d is None and context.space_data is not None:
            region_3d = getattr(context.space_data, "region_3d", None)
        if region_3d is None:
            self.report({'ERROR'}, "No active 3D viewport was found.")
            return {'CANCELLED'}

        depsgraph = context.evaluated_depsgraph_get()
        evaluated_obj = obj.evaluated_get(depsgraph)
        evaluated_mesh = evaluated_obj.to_mesh()
        if evaluated_mesh is None:
            self.report({'ERROR'}, "The evaluated mesh could not be created.")
            return {'CANCELLED'}

        try:
            if len(evaluated_mesh.vertices) < 6:
                self.report({'ERROR'}, "The selected mesh does not contain enough vertices.")
                return {'CANCELLED'}

            window_region = next(
                (
                    area_region
                    for area_region in context.area.regions
                    if area_region.type == 'WINDOW'
                ),
                None,
            )
            if window_region is None:
                self.report({'ERROR'}, "No 3D viewport window region was found.")
                return {'CANCELLED'}

            view_matrix = region_3d.view_matrix.copy()
            inverse_view_matrix = view_matrix.inverted_safe()
            world_matrix = evaluated_obj.matrix_world.copy()

            projected_points = [None] * len(evaluated_mesh.vertices)
            view_points = [None] * len(evaluated_mesh.vertices)
            visible_vertex_indices = []

            for vertex in evaluated_mesh.vertices:
                world_coordinate = world_matrix @ vertex.co
                screen_coordinate = view3d_utils.location_3d_to_region_2d(
                    window_region,
                    region_3d,
                    world_coordinate,
                    default=None,
                )
                if screen_coordinate is None:
                    continue
                if not (
                    0.0 <= screen_coordinate.x < window_region.width and
                    0.0 <= screen_coordinate.y < window_region.height
                ):
                    continue

                # Intentionally no ray cast or depth-buffer test here. Vertices
                # hidden behind other geometry remain part of the selected area.
                view_coordinate = view_matrix @ world_coordinate.to_4d()
                projected_points[vertex.index] = (
                    view_coordinate.x,
                    view_coordinate.y,
                )
                view_points[vertex.index] = Vector((
                    view_coordinate.x,
                    view_coordinate.y,
                    view_coordinate.z,
                ))
                visible_vertex_indices.append(vertex.index)

            if len(visible_vertex_indices) < 6:
                self.report({
                    'ERROR'
                }, "Fewer than six object vertices are inside the current 3D viewport.")
                return {'CANCELLED'}

            origin_world = obj.matrix_world.translation.copy()
            origin_view = view_matrix @ origin_world.to_4d()
            result = _find_best_projected_circle(
                evaluated_mesh,
                projected_points,
                (origin_view.x, origin_view.y),
                visible_vertex_indices,
                view_points,
            )

            if result is None:
                self.report({
                    'ERROR'
                }, (
                    "No suitable circular edge loop was detected inside the current "
                    "viewport. Focus the desired axis area and look approximately "
                    "straight onto its circular plane."
                ))
                return {'CANCELLED'}

            # Place the origin on the detected circle plane instead of retaining
            # its previous depth. The plane equation provides the correct depth
            # even when the user is not looking perfectly straight at the ring.
            # A very small shift along the detected axis towards the camera puts
            # the origin just outside the mesh skin without leaving the axis.
            normal_view = result["normal_view"].copy()
            if normal_view.length <= 1.0e-12 or abs(normal_view.z) <= 1.0e-9:
                self.report({'ERROR'}, "The detected circle plane is not usable.")
                return {'CANCELLED'}
            normal_view.normalize()

            centroid_view = result["centroid_view"]
            center_plane_z = centroid_view.z - (
                normal_view.x * (result["center_x"] - centroid_view.x) +
                normal_view.y * (result["center_y"] - centroid_view.y)
            ) / normal_view.z

            if normal_view.z < 0.0:
                normal_view.negate()
            outward_offset = max(result["radius"] * 0.001, 1.0e-6)
            target_view_position = Vector((
                result["center_x"],
                result["center_y"],
                center_plane_z,
            )) + normal_view * outward_offset
            target_view = Vector((
                target_view_position.x,
                target_view_position.y,
                target_view_position.z,
                1.0,
            ))
            target_world_4d = inverse_view_matrix @ target_view
            if abs(target_world_4d.w) > 1.0e-12:
                target_world = target_world_4d.xyz / target_world_4d.w
            else:
                target_world = target_world_4d.xyz

            local_axis = _get_local_axis_from_view_normal(
                obj,
                result["normal_view"],
                inverse_view_matrix,
            )
            if local_axis is None:
                self.report({'ERROR'}, "The local joint axis could not be determined.")
                return {'CANCELLED'}

            _move_mesh_origin_to_world_position(obj, target_world)
            _replace_joint_axis_prefix(obj, local_axis)
            context.view_layer.objects.active = obj
            obj.select_set(True)

            self.report({
                'INFO'
            }, (
                f"Origin moved to detected axis center and object marked as "
                f"--Joint {{{local_axis}}}-- "
                f"({result['inliers']} supporting vertices from "
                f"{result['visible_vertices']} viewport vertices, "
                f"{result['coverage'] * 100.0:.0f}% circle coverage, "
                f"{result['view_angle_degrees']:.1f} degree view angle)."
            ))
            return {'FINISHED'}
        finally:
            evaluated_obj.to_mesh_clear()


class PLCLAB_OT_insert_tcp_cube(bpy.types.Operator):
    bl_idname = "plclab.insert_tcp_cube"
    bl_label = "Insert TCP Objekt (Cube)"
    bl_description = (
        "Create a cube-sized TCP extension as a child of the selected Joint "
        "object. The TCP has local rotation 0/0/0 and its origin on the outer face"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        selected_objects = list(context.selected_objects)
        if len(selected_objects) != 1:
            self.report({'ERROR'}, "Select exactly one Joint object.")
            return {'CANCELLED'}

        joint_obj = selected_objects[0]
        if joint_obj.type != 'MESH':
            self.report({'ERROR'}, "The selected Joint object must be a mesh object.")
            return {'CANCELLED'}
        if joint_obj.mode != 'OBJECT':
            self.report({'ERROR'}, "Switch the selected Joint object to Object Mode first.")
            return {'CANCELLED'}

        local_axis = _extract_joint_axis(joint_obj.name)
        if local_axis is None:
            self.report({
                'ERROR'
            }, "The selected object name must contain --Joint {X}--, --Joint {Y}-- or --Joint {Z}--.")
            return {'CANCELLED'}

        try:
            tcp_obj = _create_tcp_extension_cube(context, joint_obj, local_axis)
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        except Exception as error:
            self.report({'ERROR'}, f"The TCP cube could not be created: {error}")
            return {'CANCELLED'}

        bpy.ops.object.select_all(action='DESELECT')
        tcp_obj.select_set(True)
        context.view_layer.objects.active = tcp_obj

        self.report({
            'INFO'
        }, (
            f"Created '{tcp_obj.name}' as a child of '{joint_obj.name}'. "
            f"Local rotation is 0/0/0 and the origin is on the positive "
            f"{local_axis} outer face."
        ))
        return {'FINISHED'}



class PLCLAB_OT_insert_robotpos_cone(bpy.types.Operator):
    bl_idname = "plclab.insert_robotpos_cone"
    bl_label = "Insert {RobotPos} Cone"
    bl_description = (
        "Duplicate the selected TCP object, convert it into a cube-sized "
        "square pyramid and place it 1 cm beyond the TCP mesh"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        selected_objects = list(context.selected_objects)
        if len(selected_objects) != 1:
            self.report({'ERROR'}, "Select exactly one TCP object.")
            return {'CANCELLED'}

        tcp_obj = selected_objects[0]
        if tcp_obj.type != 'MESH':
            self.report({'ERROR'}, "The selected TCP object must be a mesh object.")
            return {'CANCELLED'}
        if tcp_obj.mode != 'OBJECT':
            self.report({'ERROR'}, "Switch the selected TCP object to Object Mode first.")
            return {'CANCELLED'}

        local_axis = _extract_tcp_axis(tcp_obj.name)
        if local_axis is None:
            self.report({
                'ERROR'
            }, "The selected object name must contain {TCP} {x}, {TCP} {y} or {TCP} {z}.")
            return {'CANCELLED'}

        robot_kinematics_obj = _find_robot_kinematics_ancestor(tcp_obj)
        if robot_kinematics_obj is None:
            self.report({
                'ERROR'
            }, (
                "No parent object containing {RobotKinematicsV2} was found "
                "in the selected TCP object's parent hierarchy."
            ))
            return {'CANCELLED'}

        try:
            robotpos_obj, side_length, gap = _create_robotpos_cone(
                context,
                tcp_obj,
                robot_kinematics_obj,
                local_axis,
            )
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        except Exception as error:
            self.report({'ERROR'}, f"The RobotPos object could not be created: {error}")
            return {'CANCELLED'}

        bpy.ops.object.select_all(action='DESELECT')
        robotpos_obj.select_set(True)
        context.view_layer.objects.active = robotpos_obj

        self.report({
            'INFO'
        }, (
            f"Created '{robotpos_obj.name}' from the selected TCP object. "
            f"Direct parent: '{robot_kinematics_obj.name}'. "
            f"Cube side before tapering: {side_length:.4f}; mesh gap: 1 cm. "
            f"The TCP rotation was retained and was not applied; the origin is at the pyramid tip."
        ))
        return {'FINISHED'}



class PLCLAB_OT_scale_robot_1m(bpy.types.Operator):
    bl_idname = "plclab.scale_robot_1m"
    bl_label = "Scale Robot 1m"
    bl_description = (
        "Uniformly scale at least six selected robot objects so that the largest "
        "combined dimension is approximately 1 metre, then apply the scale"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        selected_objects = list(context.selected_objects)
        if len(selected_objects) < 6:
            self.report({
                'ERROR'
            }, "Select all robot objects. At least six selected objects are required.")
            return {'CANCELLED'}

        if context.mode != 'OBJECT':
            self.report({'ERROR'}, "Switch to Object Mode before scaling the robot.")
            return {'CANCELLED'}

        depsgraph = context.evaluated_depsgraph_get()
        bounds = _combined_world_bounds(selected_objects, depsgraph)
        if bounds is None:
            self.report({'ERROR'}, "No usable geometry was found in the selected objects.")
            return {'CANCELLED'}

        minimum, maximum, dimensions = bounds
        current_size_world = max(dimensions.x, dimensions.y, dimensions.z)
        if current_size_world <= 1.0e-12:
            self.report({'ERROR'}, "The selected robot has no measurable size.")
            return {'CANCELLED'}

        unit_scale = context.scene.unit_settings.scale_length
        if unit_scale <= 1.0e-12:
            unit_scale = 1.0
        target_size_world = 1.0 / unit_scale
        scale_factor = target_size_world / current_size_world

        selected_set = set(selected_objects)
        selected_roots = [
            obj for obj in selected_objects
            if obj.parent not in selected_set
        ]
        if not selected_roots:
            self.report({'ERROR'}, "No root object could be determined from the selection.")
            return {'CANCELLED'}

        # Keep the robot base in place whenever a clear root is available. Prefer
        # the selected RobotKinematicsV2 object, then a single selected hierarchy
        # root. Fall back to the combined bounding-box centre for multiple roots.
        robot_roots = [
            obj for obj in selected_roots
            if "{RobotKinematicsV2}" in obj.name
        ]
        if len(robot_roots) == 1:
            pivot_world = robot_roots[0].matrix_world.translation.copy()
        elif len(selected_roots) == 1:
            pivot_world = selected_roots[0].matrix_world.translation.copy()
        else:
            pivot_world = (minimum + maximum) * 0.5

        original_active = context.view_layer.objects.active
        scale_matrix = (
            Matrix.Translation(pivot_world)
            @ Matrix.Scale(scale_factor, 4)
            @ Matrix.Translation(-pivot_world)
        )

        try:
            # Only selected hierarchy roots are transformed directly. Their selected
            # children follow through parenting and are therefore not scaled twice.
            for root in selected_roots:
                root.matrix_world = scale_matrix @ root.matrix_world

            context.view_layer.update()

            # Apply scale from parents to children. Child world matrices are restored
            # after each parent operation so the robot remains visually unchanged.
            for obj in sorted(selected_objects, key=_hierarchy_depth):
                _apply_scale_preserve_children(context, obj)

            context.view_layer.update()
        except Exception as error:
            self.report({'ERROR'}, f"The robot could not be scaled: {error}")
            return {'CANCELLED'}
        finally:
            bpy.ops.object.select_all(action='DESELECT')
            for obj in selected_objects:
                if obj.name in bpy.data.objects:
                    obj.select_set(True)
            if original_active is not None and original_active.name in bpy.data.objects:
                context.view_layer.objects.active = original_active
            elif selected_objects:
                context.view_layer.objects.active = selected_objects[0]

        final_bounds = _combined_world_bounds(selected_objects, context.evaluated_depsgraph_get())
        final_size_metres = 1.0
        if final_bounds is not None:
            final_dimensions = final_bounds[2]
            final_size_metres = max(
                final_dimensions.x,
                final_dimensions.y,
                final_dimensions.z,
            ) * unit_scale

        current_size_metres = current_size_world * unit_scale
        self.report({
            'INFO'
        }, (
            f"Scaled {len(selected_objects)} objects from approximately "
            f"{current_size_metres:.4g} m to {final_size_metres:.4g} m "
            f"(factor {scale_factor:.6g}) and applied the scale."
        ))
        return {'FINISHED'}

class PLCLAB_OT_select_all_children(bpy.types.Operator):
    bl_idname = "plclab.select_all_children"
    bl_label = "Select All Children"
    @classmethod
    def poll(cls, context): return context.selected_objects
    def execute(self, context):
        to_select = set(context.selected_objects)
        for obj in context.selected_objects: to_select.update(get_all_children_recursively(obj))
        bpy.ops.object.select_all(action='DESELECT')
        for obj in to_select: obj.select_set(True)
        self.report({'INFO'}, f"Selected {len(to_select)} objects (parents + children).")
        return {'FINISHED'}

class PLCLAB_OT_select_skill_objects(bpy.types.Operator):
    bl_idname = "plclab.select_skill_objects"
    bl_label = "Select All Skill Objects"
    @classmethod
    def poll(cls, context): return bool(context.view_layer.objects)
    def execute(self, context):
        bpy.ops.object.select_all(action='DESELECT')
        skill_pattern = re.compile(r"\{[^}]*\}")
        selected_objects = []
        for obj in context.view_layer.objects:
            if skill_pattern.search(obj.name):
                obj.select_set(True)
                selected_objects.append(obj)
        if selected_objects: context.view_layer.objects.active = selected_objects[0]
        self.report({'INFO'}, f"Selected {len(selected_objects)} skill objects.")
        return {'FINISHED'}

class PLCLAB_OT_select_non_skill_objects(bpy.types.Operator):
    bl_idname = "plclab.select_non_skill_objects"
    bl_label = "Select All Non-Skill Objects"
    @classmethod
    def poll(cls, context): return bool(context.view_layer.objects)
    def execute(self, context):
        bpy.ops.object.select_all(action='DESELECT')
        skill_pattern = re.compile(r"\{[^}]*\}")
        selected_objects = []
        for obj in context.view_layer.objects:
            if not skill_pattern.search(obj.name):
                obj.select_set(True)
                selected_objects.append(obj)
        if selected_objects: context.view_layer.objects.active = selected_objects[0]
        self.report({'INFO'}, f"Selected {len(selected_objects)} non-skill objects.")
        return {'FINISHED'}

# ### START: KORRIGIERTER OPERATOR ###
class PLCLAB_OT_make_all_visible(bpy.types.Operator):
    """Unhides all objects in the viewport, including those disabled with the monitor icon"""
    bl_idname = "plclab.make_all_visible"
    bl_label = "Make All Objects Visible"
    
    @classmethod
    def poll(cls, context):
        return bool(bpy.data.objects)
        
    def execute(self, context):
        bpy.ops.object.hide_view_clear()        
        return {'FINISHED'}
# ### ENDE: KORRIGIERTER OPERATOR ###

class PLCLAB_OT_select_all_empties(bpy.types.Operator):
    bl_idname = "plclab.select_all_empties"
    bl_label = "Select All Empties"
    @classmethod
    def poll(cls, context): return bool(context.view_layer.objects)
    def execute(self, context):
        bpy.ops.object.select_all(action='DESELECT')
        empties = [obj for obj in context.view_layer.objects if obj.type == 'EMPTY']
        for obj in empties: obj.select_set(True)
        if empties: context.view_layer.objects.active = empties[0]
        self.report({'INFO'}, f"{len(empties)} Empties selected.")
        return {'FINISHED'}
        
class PLCLAB_OT_duplicate_with_children(bpy.types.Operator):
    bl_idname = "plclab.duplicate_with_children"
    bl_label = "Duplicate Sel. Objects with Children"
    @classmethod
    def poll(cls, context): return context.selected_objects
    def execute(self, context):
        objects_to_duplicate = set(context.selected_objects)
        for obj in context.selected_objects: objects_to_duplicate.update(get_all_children_recursively(obj))
        bpy.ops.object.select_all(action='DESELECT')
        for obj in objects_to_duplicate: obj.select_set(True)
        bpy.ops.object.duplicate_move(OBJECT_OT_duplicate={"linked": False, "mode": 'TRANSLATION'}, TRANSFORM_OT_translate={"value": (0.01, 0, 0)})
        self.report({'INFO'}, f"Duplicated {len(objects_to_duplicate)} objects with children.")
        return {'FINISHED'}
        
class PLCLAB_OT_remove_skill_tags(bpy.types.Operator):
    bl_idname = "plclab.remove_skill_tags"
    bl_label = "Remove Skills"
    @classmethod
    def poll(cls, context): return context.selected_objects
    def execute(self, context):
        count = 0
        for obj in context.selected_objects:
            new_name = re.sub(r"\{[^}]*\}", "", obj.name)
            if new_name != obj.name:
                obj.name = new_name
                count += 1
        self.report({'INFO'}, f"Removed skill tags from {count} objects.")
        return {'FINISHED'}
# ... (Restliche Operatoren für Cleanup bleiben unverändert) ...
class PLCLAB_OT_remove_selected_materials(bpy.types.Operator):
    bl_idname = "plclab.remove_selected_materials"
    bl_label = "Remove Materials on Selected"
    @classmethod
    def poll(cls, context): return context.selected_objects
    def execute(self, context):
        count = 0
        for obj in context.selected_objects:
            if obj.type == 'MESH' and obj.material_slots:
                obj.data.materials.clear()
                count += 1
        self.report({'INFO'}, f"Removed materials from {count} selected objects.")
        return {'FINISHED'}
class PLCLAB_OT_delete_all_materials(bpy.types.Operator):
    bl_idname = "plclab.delete_all_materials"
    bl_label = "Delete All Materials"
    @classmethod
    def poll(cls, context): return len(bpy.data.materials) > 0
    def execute(self, context):
        mats = list(bpy.data.materials)
        num_deleted = len(mats)
        for m in mats: bpy.data.materials.remove(m, do_unlink=True)
        self.report({'INFO'}, f"{num_deleted} materials were deleted.")
        return {'FINISHED'}
    def invoke(self, context, event): return context.window_manager.invoke_confirm(self, event)
class PLCLAB_OT_delete_none_pl3s_materials(bpy.types.Operator):
    bl_idname = "plclab.delete_none_pl3s_materials"
    bl_label = "Delete Non-PLC-Lab 3D Materials"
    @classmethod
    def poll(cls, context): return len(bpy.data.materials) > 0
    def execute(self, context):
        count = 0
        for mat in list(bpy.data.materials):
            if not mat.name.startswith("pl3s_"):
                bpy.data.materials.remove(mat, do_unlink=True)
                count += 1
        self.report({'INFO'}, f"Deleted {count} non-PLC-Lab 3D materials.")
        return {'FINISHED'}
class PLCLAB_OT_remove_duplicate_materials(bpy.types.Operator):
    bl_idname = "plclab.remove_duplicate_materials"
    bl_label = "Remove Duplicate Materials"
    @classmethod
    def poll(cls, context): return len(bpy.data.materials) > 0
    def execute(self, context):
        pattern = re.compile(r"(.*)\.\d{3}$")
        replaced, removed = 0, 0
        for mat in list(bpy.data.materials):
            m = pattern.match(mat.name)
            if not m: continue
            base = bpy.data.materials.get(m.group(1))
            if not base: continue
            for obj in bpy.data.objects:
                for slot in obj.material_slots:
                    if slot.material == mat:
                        slot.material = base
                        replaced += 1
            bpy.data.materials.remove(mat, do_unlink=True)
            removed += 1
        self.report({'INFO'}, f"Removed {removed} duplicates and replaced {replaced} slots.")
        return {'FINISHED'}
class PLCLAB_OT_delete_all_collections(bpy.types.Operator):
    bl_idname = "plclab.delete_all_collections"
    bl_label = "Dissolve Specific Collections"
    bl_description = "Resolves collections with '{do_not_render_in_studio}' objects. Content is moved to the parent."
    @classmethod
    def poll(cls, context): return len(context.scene.collection.children) > 0
    def execute(self, context):
        def get_all_objects_recursively(collection):
            objects = list(collection.objects)
            for child_collection in collection.children: objects.extend(get_all_objects_recursively(child_collection))
            return objects
        collections_to_dissolve = []
        search_string = "{do_not_render_in_studio}"
        for coll in list(context.scene.collection.children):
            if any(search_string in obj.name for obj in get_all_objects_recursively(coll)):
                collections_to_dissolve.append(coll)
        if not collections_to_dissolve:
            self.report({'INFO'}, "No matching collections to dissolve found.")
            return {'CANCELLED'}
        dissolved_count = 0
        for coll in collections_to_dissolve:
            parent_collection = next((p for p in bpy.data.collections if coll.name in p.children), context.scene.collection)
            for obj in list(coll.objects): parent_collection.objects.link(obj)
            for child_coll in list(coll.children): parent_collection.children.link(child_coll)
            try:
                bpy.data.collections.remove(coll)
                dissolved_count += 1
            except Exception as e:
                self.report({'WARNING'}, f"Could not delete collection '{coll.name}': {e}")
        self.report({'INFO'}, f"{dissolved_count} collection(s) dissolved. Content was preserved.")
        return {'FINISHED'}
    def invoke(self, context, event): return context.window_manager.invoke_confirm(self, event)
    
# =============================================================================
# === UI PANELS ===============================================================
# =============================================================================
# (Der UI-Teil bleibt unverändert, da die bl_idname des Buttons gleich ist)
class PLCLAB_PT_main_panel(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'PLC-Lab 3D'
    bl_label = "PLC-Lab 3D Tools"
    def draw(self, context):
        layout = self.layout
        v = bl_info["version"]
        layout.label(text=f"Version {v[0]}.{v[1]}", icon='PLUGIN')

class PLCLAB_PT_SkillPanelBase(PLCLAB_PT_main_panel):
    bl_parent_id = "PLCLAB_PT_main_panel"
    bl_options = {'DEFAULT_CLOSED'}
    skill_definitions = [] 
    def draw(self, context):
        layout = self.layout
        layout.operator("plclab.remove_skill_tags", icon='X')
        for ident, _, _ in self.skill_definitions:
            layout.operator(f"plclab.add_{ident}_skill")
class PLCLAB_PT_skill_sensors(PLCLAB_PT_SkillPanelBase):
    bl_label = "Skill Sensors"
    skill_definitions = SKILL_SENSORS
class PLCLAB_PT_skill_actuators(PLCLAB_PT_SkillPanelBase):
    bl_label = "Skill Actuators"
    skill_definitions = SKILL_ACTUATORS
class PLCLAB_PT_skill_other(PLCLAB_PT_SkillPanelBase):
    bl_label = "Skill Other"
    skill_definitions = SKILL_OTHER

class PLCLAB_PT_robot(PLCLAB_PT_main_panel):
    bl_parent_id = "PLCLAB_PT_main_panel"
    bl_label = "Robot"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        layout.operator("plclab.remove_skill_tags", icon='X')
        row = layout.row(align=True)
        row.operator("plclab.add_x_skill")
        row.operator("plclab.add_y_skill")
        row.operator("plclab.add_z_skill")
        layout.separator()
        layout.operator("plclab.add_robotkinematics_skill")
        layout.operator("plclab.try_find_axis_origin", icon='PIVOT_CURSOR')
        layout.operator("plclab.insert_tcp_cube", icon='MESH_CUBE')
        layout.operator("plclab.insert_robotpos_cone", icon='MESH_CONE')
        layout.operator("plclab.scale_robot_1m", icon='FULLSCREEN_ENTER')

class PLCLAB_PT_tools(PLCLAB_PT_main_panel):
    bl_parent_id = "PLCLAB_PT_main_panel"
    bl_label = "Tools"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        
        layout.operator("plclab.select_all_children", icon='OUTLINER_OB_GROUP_INSTANCE')
        layout.operator("plclab.select_skill_objects", icon='VIEWZOOM')
        layout.operator("plclab.select_non_skill_objects", icon='SNAP_OFF')
        layout.operator("plclab.duplicate_with_children", icon='DUPLICATE')
        layout.operator("plclab.make_all_visible", icon='HIDE_OFF')
        layout.operator("plclab.select_all_empties", icon='EMPTY_DATA')

class PLCLAB_PT_skill_modifiers(PLCLAB_PT_main_panel):
    bl_parent_id = "PLCLAB_PT_main_panel"
    bl_label = "Skill Modifiers"
    bl_options = {'DEFAULT_CLOSED'}
    def draw(self, context): pass
class PLCLAB_PT_skill_modifiers_indication_lights(PLCLAB_PT_skill_modifiers):
    bl_parent_id = "PLCLAB_PT_skill_modifiers"
    bl_label = "For Indication Lights"
    bl_options = {'DEFAULT_CLOSED'}
    def draw(self, context):
        layout = self.layout
        layout.operator("plclab.remove_skill_tags", icon='X')
        row = layout.row(align=True)
        row.operator("plclab.add_white_skill")
        row.operator("plclab.add_green_skill")
        row = layout.row(align=True)
        row.operator("plclab.add_red_skill")
        row.operator("plclab.add_gray_skill")
        row = layout.row(align=True)
        row.operator("plclab.add_blue_skill")
        row.operator("plclab.add_yellow_skill")
class PLCLAB_PT_skill_modifiers_buttons(PLCLAB_PT_SkillPanelBase):
    bl_parent_id = "PLCLAB_PT_skill_modifiers"
    bl_label = "For Buttons / Switch"
    skill_definitions = SKILL_MODIFIERS_BUTTONS
class PLCLAB_PT_skill_modifiers_other(PLCLAB_PT_SkillPanelBase):
    bl_parent_id = "PLCLAB_PT_skill_modifiers"
    bl_label = "Other"
    skill_definitions = SKILL_MODIFIERS_OTHER
class PLCLAB_PT_skill_modifiers_reference_axis(PLCLAB_PT_skill_modifiers):
    bl_parent_id = "PLCLAB_PT_skill_modifiers"
    bl_label = "Reference Axis"
    bl_options = {'DEFAULT_CLOSED'}
    def draw(self, context):
        layout = self.layout
        layout.operator("plclab.remove_skill_tags", icon='X')
        row = layout.row(align=True)
        row.operator("plclab.add_x_skill")
        row.operator("plclab.add_y_skill")
        row.operator("plclab.add_z_skill")
        row = layout.row(align=True)
        row.operator("plclab.add_neg_x_skill")
        row.operator("plclab.add_neg_y_skill")
        row.operator("plclab.add_neg_z_skill")
class PLCLAB_PT_cleanup(PLCLAB_PT_main_panel):
    bl_parent_id = "PLCLAB_PT_main_panel"
    bl_label = "Cleanup"
    bl_options = {'DEFAULT_CLOSED'}
    def draw(self, context):
        layout = self.layout
        layout.operator("plclab.remove_selected_materials")
        layout.operator("plclab.remove_duplicate_materials")
        layout.operator("plclab.delete_none_pl3s_materials")
        layout.operator("plclab.delete_all_materials")
        layout.operator("plclab.delete_all_collections", icon='OUTLINER_COLLECTION')
class PLCLAB_PT_export(PLCLAB_PT_main_panel):
    bl_parent_id = "PLCLAB_PT_main_panel"
    bl_label = "Export"
    bl_options = {'DEFAULT_CLOSED'}
    def draw(self, context):
        self.layout.operator("plclab.apply_scale_and_export_fbx")
        
# =============================================================================
# === REGISTRIERUNG ===========================================================
# =============================================================================
# (Auch die Registrierung bleibt unverändert)
static_classes = (
    PLCLAB_OT_apply_scale_and_export_fbx,
    PLCLAB_OT_try_find_axis_origin,
    PLCLAB_OT_insert_tcp_cube,
    PLCLAB_OT_insert_robotpos_cone,
    PLCLAB_OT_scale_robot_1m,
    PLCLAB_OT_select_all_children,
    PLCLAB_OT_select_skill_objects,
    PLCLAB_OT_select_non_skill_objects,
    PLCLAB_OT_make_all_visible,
    PLCLAB_OT_select_all_empties,
    PLCLAB_OT_duplicate_with_children,
    PLCLAB_OT_remove_skill_tags,
    PLCLAB_OT_remove_selected_materials,
    PLCLAB_OT_remove_duplicate_materials,
    PLCLAB_OT_delete_none_pl3s_materials,
    PLCLAB_OT_delete_all_materials,
    PLCLAB_OT_delete_all_collections,
    PLCLAB_PT_main_panel,
    PLCLAB_PT_skill_sensors,
    PLCLAB_PT_skill_actuators,
    PLCLAB_PT_skill_other,
    PLCLAB_PT_robot,
    PLCLAB_PT_tools,
    PLCLAB_PT_skill_modifiers,
    PLCLAB_PT_skill_modifiers_indication_lights,
    PLCLAB_PT_skill_modifiers_buttons,
    PLCLAB_PT_skill_modifiers_reference_axis,
    PLCLAB_PT_skill_modifiers_other,
    PLCLAB_PT_cleanup,
    PLCLAB_PT_export,
)

classes_to_register = static_classes + tuple(dynamically_created_classes)

def register():
    for cls in classes_to_register:
        bpy.utils.register_class(cls)

def unregister():
    for cls in reversed(classes_to_register):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register()
