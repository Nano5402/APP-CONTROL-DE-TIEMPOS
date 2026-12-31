"""Motor de renderizado geométrico 3D puro en tiempo real para Utilín.

Construye la malla 3D completa de Utilín (cabeza cúbica biselada, torso esférico,
extremidades articuladas y pantalla facial texturizada con proyección en perspectiva)
y la dibuja con iluminación Lambertiana, especular Blinn-Phong, eliminación de caras
ocultas y algoritmo de ordenamiento por profundidad (Painter's Algorithm).
"""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QTransform,
)


class Vector3:
    """Vector tridimensional matemático optimizado con operaciones vectoriales."""

    __slots__ = ("x", "y", "z")

    def __init__(self, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> None:
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)

    def __add__(self, o: Vector3) -> Vector3:
        return Vector3(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o: Vector3) -> Vector3:
        return Vector3(self.x - o.x, self.y - o.y, self.z - o.z)

    def __mul__(self, s: float) -> Vector3:
        return Vector3(self.x * s, self.y * s, self.z * s)

    def length(self) -> float:
        return math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z)

    def normalized(self) -> Vector3:
        l = self.length()
        if l < 1e-6:
            return Vector3(0.0, 1.0, 0.0)
        return Vector3(self.x / l, self.y / l, self.z / l)

    def dot(self, o: Vector3) -> float:
        return self.x * o.x + self.y * o.y + self.z * o.z

    def cross(self, o: Vector3) -> Vector3:
        return Vector3(
            self.y * o.z - self.z * o.y,
            self.z * o.x - self.x * o.z,
            self.x * o.y - self.y * o.x,
        )

    def rotate_y(self, angle_rad: float) -> Vector3:
        c = math.cos(angle_rad)
        s = math.sin(angle_rad)
        return Vector3(self.x * c + self.z * s, self.y, -self.x * s + self.z * c)

    def rotate_x(self, angle_rad: float) -> Vector3:
        c = math.cos(angle_rad)
        s = math.sin(angle_rad)
        return Vector3(self.x, self.y * c - self.z * s, self.y * s + self.z * c)

    def rotate_z(self, angle_rad: float) -> Vector3:
        c = math.cos(angle_rad)
        s = math.sin(angle_rad)
        return Vector3(self.x * c - self.y * s, self.x * s + self.y * c, self.z)


class Malla3D:
    """Contenedor de geometría 3D con vértices y caras poligonales."""

    def __init__(self) -> None:
        self.vertices: list[Vector3] = []
        self.caras: list[dict] = []

    def agregar_cabeza_redondeada(
        self,
        centro: Vector3,
        ancho: float = 74.0,
        alto: float = 66.0,
        profundidad: float = 52.0,
        color: QColor = QColor(0, 71, 171),
    ) -> None:
        cx, cy, cz = centro.x, centro.y, centro.z
        w2 = ancho * 0.5
        h2 = alto * 0.5
        d2 = profundidad * 0.5

        pts = [
            Vector3(cx - w2, cy - h2, cz + d2),
            Vector3(cx + w2, cy - h2, cz + d2),
            Vector3(cx + w2, cy + h2, cz + d2),
            Vector3(cx - w2, cy + h2, cz + d2),
            Vector3(cx - w2 * 0.92, cy - h2 * 0.95, cz - d2),
            Vector3(cx + w2 * 0.92, cy - h2 * 0.95, cz - d2),
            Vector3(cx + w2 * 0.92, cy + h2 * 0.95, cz - d2),
            Vector3(cx - w2 * 0.92, cy + h2 * 0.95, cz - d2),
        ]
        start_idx = len(self.vertices)
        self.vertices.extend(pts)

        # Caras del chasis
        self.caras.append({"indices": [start_idx + 5, start_idx + 4, start_idx + 7, start_idx + 6], "color": color.darker(115), "type": "cuerpo"})
        self.caras.append({"indices": [start_idx + 3, start_idx + 2, start_idx + 6, start_idx + 7], "color": color.lighter(112), "type": "cuerpo"})
        self.caras.append({"indices": [start_idx + 4, start_idx + 5, start_idx + 1, start_idx + 0], "color": color.darker(125), "type": "cuerpo"})
        self.caras.append({"indices": [start_idx + 1, start_idx + 5, start_idx + 6, start_idx + 2], "color": color.darker(108), "type": "cuerpo"})
        self.caras.append({"indices": [start_idx + 4, start_idx + 0, start_idx + 3, start_idx + 7], "color": color.darker(108), "type": "cuerpo"})
        self.caras.append({"indices": [start_idx + 0, start_idx + 1, start_idx + 2, start_idx + 3], "color": color, "type": "marco_cabeza"})

    def agregar_pantalla_facial(
        self,
        centro: Vector3,
        ancho: float = 60.0,
        alto: float = 54.0,
        offset_z: float = 26.4,
    ) -> None:
        cx, cy, cz = centro.x, centro.y, centro.z + offset_z
        w2 = ancho * 0.5
        h2 = alto * 0.5
        start_idx = len(self.vertices)
        self.vertices.extend([
            Vector3(cx - w2, cy - h2, cz),
            Vector3(cx + w2, cy - h2, cz),
            Vector3(cx + w2, cy + h2, cz),
            Vector3(cx - w2, cy + h2, cz),
        ])
        self.caras.append({
            "indices": [start_idx, start_idx + 1, start_idx + 2, start_idx + 3],
            "color": QColor(255, 255, 255),
            "type": "pantalla_cara",
        })

    def agregar_capsula_suave(
        self,
        centro: Vector3,
        rx: float = 35.0,
        ry: float = 31.0,
        rz: float = 28.0,
        segs_lat: int = 8,
        segs_lon: int = 12,
        color: QColor = QColor(0, 71, 171),
    ) -> None:
        start_idx = len(self.vertices)
        for i in range(segs_lat + 1):
            v = i / segs_lat
            phi = v * math.pi
            for j in range(segs_lon):
                u = j / segs_lon
                theta = u * 2.0 * math.pi
                x = math.sin(phi) * math.cos(theta) * rx
                y = math.cos(phi) * ry
                z = math.sin(phi) * math.sin(theta) * rz
                self.vertices.append(Vector3(centro.x + x, centro.y + y, centro.z + z))

        for i in range(segs_lat):
            for j in range(segs_lon):
                next_j = (j + 1) % segs_lon
                p1 = start_idx + i * segs_lon + j
                p2 = start_idx + i * segs_lon + next_j
                p3 = start_idx + (i + 1) * segs_lon + next_j
                p4 = start_idx + (i + 1) * segs_lon + j
                self.caras.append({
                    "indices": [p1, p2, p3, p4],
                    "color": color,
                    "type": "cuerpo",
                })


def generar_textura_cara_hd(blink: bool = False, pupil_dx: float = 0.0, pupil_dy: float = 0.0) -> QImage:
    """Genera la textura procedural nítida de la pantalla de Utilín."""
    tex_w, tex_h = 256, 256
    img = QImage(tex_w, tex_h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # 1. Marco frontal redondeado blanco satinado
    r_face = QRectF(4, 4, tex_w - 8, tex_h - 8)
    path_screen = QPainterPath()
    path_screen.addRoundedRect(r_face, 38, 38)

    grad_screen = QLinearGradient(0, 0, 0, tex_h)
    grad_screen.setColorAt(0.0, QColor(255, 255, 255))
    grad_screen.setColorAt(0.7, QColor(248, 250, 252))
    grad_screen.setColorAt(1.0, QColor(238, 242, 246))
    p.setBrush(grad_screen)
    p.setPen(QPen(QColor(186, 205, 225), 2.5))
    p.drawPath(path_screen)

    # Bisel interior sutil
    path_inner = QPainterPath()
    path_inner.addRoundedRect(QRectF(9, 9, tex_w - 18, tex_h - 18), 34, 34)
    p.setPen(QPen(QColor(255, 255, 255, 180), 1.5))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path_inner)

    cx = tex_w * 0.5
    cy = tex_h * 0.46

    # 2. Logotipo espiral estilizado de Gente Útil ("G")
    g_path = QPainterPath()
    gx, gy = cx, cy - 8
    p.setPen(QPen(QColor(0, 61, 149), 17.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    g_path.moveTo(gx + 25, gy - 30)
    g_path.lineTo(gx - 30, gy - 30)
    g_path.lineTo(gx - 30, gy + 30)
    g_path.lineTo(gx + 30, gy + 30)
    g_path.lineTo(gx + 30, gy)
    g_path.lineTo(gx - 2, gy)
    p.drawPath(g_path)

    # 3. Ojos 3D expresivos
    p_x = pupil_dx * 10.0
    p_y = pupil_dy * 10.0

    if blink:
        # Guiño feliz
        p.setPen(QPen(QColor(15, 23, 42), 7.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(cx - 66, cy - 4), QPointF(cx - 45, cy + 9))
        p.drawLine(QPointF(cx - 45, cy + 9), QPointF(cx - 24, cy - 4))
        p.drawLine(QPointF(cx + 24, cy - 4), QPointF(cx + 45, cy + 9))
        p.drawLine(QPointF(cx + 45, cy + 9), QPointF(cx + 66, cy - 4))
    else:
        # Pupilas
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(15, 23, 42))
        p.drawEllipse(QPointF(cx - 46 + p_x, cy + p_y), 14.5, 17.5)
        p.drawEllipse(QPointF(cx + 46 + p_x, cy + p_y), 14.5, 17.5)

        # Destellos especulares
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QPointF(cx - 50 + p_x, cy - 6 + p_y), 5.5, 5.5)
        p.drawEllipse(QPointF(cx + 42 + p_x, cy - 6 + p_y), 5.5, 5.5)

    # 4. Boca sonriente
    mouth_path = QPainterPath()
    mouth_path.moveTo(cx - 22, cy + 46)
    mouth_path.quadTo(cx, cy + 70, cx + 22, cy + 46)
    mouth_path.closeSubpath()
    p.setPen(QPen(QColor(15, 23, 42), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(QColor(225, 29, 72))
    p.drawPath(mouth_path)

    p.end()
    return img


def construir_malla_utilin_3d(wave_arm_angle: float = 0.4, walk_cycle: float = 0.0) -> Malla3D:
    """Construye la malla 3D completa de Utilín con extremidades y cabeza."""
    m = Malla3D()
    blue_felt = QColor(0, 71, 171)      # #0047AB
    blue_dark = QColor(0, 42, 105)      # Deep Navy

    # 1. Torso redondeado
    m.agregar_capsula_suave(Vector3(0, -28, 0), rx=35, ry=31, rz=28, segs_lat=8, segs_lon=12, color=blue_felt)

    # 2. Cabeza cúbica redondeada
    m.agregar_cabeza_redondeada(Vector3(0, 26, 0), ancho=74, alto=66, profundidad=52, color=blue_felt)

    # 3. Pantalla frontal (+Z)
    m.agregar_pantalla_facial(Vector3(0, 26, 0), ancho=60, alto=54, offset_z=26.4)

    # 4. Brazo izquierdo
    m.agregar_capsula_suave(Vector3(-42, -26, 4), rx=10, ry=18, rz=10, segs_lat=5, segs_lon=8, color=blue_felt)

    # 5. Brazo derecho saludando en 3D
    arm_x = 44 + math.sin(wave_arm_angle) * 6
    arm_y = -8 + math.cos(wave_arm_angle) * 16
    arm_z = 12 + math.sin(wave_arm_angle * 1.5) * 8
    m.agregar_capsula_suave(Vector3(arm_x, arm_y, arm_z), rx=11, ry=20, rz=11, segs_lat=5, segs_lon=8, color=blue_felt)
    # Mano / palma
    m.agregar_capsula_suave(Vector3(arm_x + 5, arm_y + 14, arm_z + 2), rx=8, ry=8, rz=7, segs_lat=4, segs_lon=6, color=blue_felt)

    # 6. Pies con apoyo plano
    foot_l_z = math.sin(walk_cycle) * 8
    foot_r_z = -math.sin(walk_cycle) * 8
    m.agregar_capsula_suave(Vector3(-18, -62, 4 + foot_l_z), rx=14, ry=9, rz=20, segs_lat=5, segs_lon=8, color=blue_dark)
    m.agregar_capsula_suave(Vector3(18, -62, 4 + foot_r_z), rx=14, ry=9, rz=20, segs_lat=5, segs_lon=8, color=blue_dark)

    return m


def exportar_archivo_obj(malla: Malla3D, ruta_destino: str | Path) -> None:
    """Exporta el modelo 3D en formato OBJ estándar compatible con Blender, Maya y visores 3D."""
    lines = ["# OBJ file of Utilin 3D Desktop Companion\n"]
    for v in malla.vertices:
        lines.append(f"v {v.x:.4f} {v.y:.4f} {v.z:.4f}\n")
    lines.append("\n")
    for f in malla.caras:
        idx = [str(i + 1) for i in f["indices"]]
        lines.append(f"f {' '.join(idx)}\n")
    Path(ruta_destino).write_text("".join(lines), encoding="utf-8")


def renderizar_utilin_3d(
    painter: QPainter,
    cx: float,
    cy: float,
    *,
    yaw_deg: float = 0.0,
    pitch_deg: float = 0.0,
    roll_deg: float = 0.0,
    wave_arm: float = 0.0,
    walk: float = 0.0,
    eye_dx: float = 0.0,
    eye_dy: float = 0.0,
    blink: bool = False,
    escala_x: float = 1.0,
    escala_y: float = 1.0,
) -> None:
    """Renderiza el modelo 3D con proyección en perspectiva, iluminación y homografía facial."""
    mesh = construir_malla_utilin_3d(wave_arm_angle=wave_arm, walk_cycle=walk)
    face_texture = generar_textura_cara_hd(blink=blink, pupil_dx=eye_dx, pupil_dy=eye_dy)

    yaw_rad = math.radians(yaw_deg)
    pitch_rad = math.radians(pitch_deg)
    roll_rad = math.radians(roll_deg)

    light_dir = Vector3(0.4, 0.7, 0.6).normalized()
    cam_dist = 280.0
    transformed_pts: list[Vector3] = []
    screen_pts: list[QPointF] = []

    for v in mesh.vertices:
        v_scaled = Vector3(v.x * escala_x, v.y * escala_y, v.z)
        p = v_scaled.rotate_y(yaw_rad).rotate_x(pitch_rad).rotate_z(roll_rad)
        transformed_pts.append(p)
        z_cam = cam_dist + p.z
        factor = cam_dist / max(10.0, z_cam)
        sx = cx + p.x * factor
        sy = cy - p.y * factor
        screen_pts.append(QPointF(sx, sy))

    sorted_faces = []
    for f in mesh.caras:
        idx = f["indices"]
        avg_z = sum(transformed_pts[i].z for i in idx) / len(idx)

        v0 = transformed_pts[idx[0]]
        v1 = transformed_pts[idx[1]]
        v2 = transformed_pts[idx[2]]
        edge1 = v1 - v0
        edge2 = v2 - v0
        normal = edge1.cross(edge2).normalized()

        # Back-face culling
        if normal.z < -0.15:
            continue

        diffuse = max(0.0, normal.dot(light_dir))
        ambient = 0.38
        view_dir = Vector3(0.0, 0.0, 1.0)
        half_vec = (light_dir + view_dir).normalized()
        specular = math.pow(max(0.0, normal.dot(half_vec)), 16) * 0.40
        total_intensity = min(1.25, ambient + diffuse * 0.62 + specular)

        base_col: QColor = f["color"]
        lit_r = int(min(255, max(0, base_col.red() * total_intensity + specular * 70)))
        lit_g = int(min(255, max(0, base_col.green() * total_intensity + specular * 70)))
        lit_b = int(min(255, max(0, base_col.blue() * total_intensity + specular * 70)))
        lit_color = QColor(lit_r, lit_g, lit_b)

        sorted_faces.append((avg_z, idx, lit_color, f.get("type", ""), normal))

    sorted_faces.sort(key=lambda item: item[0])

    for avg_z, idx, color, face_type, normal in sorted_faces:
        poly = QPolygonF([screen_pts[i] for i in idx])

        if face_type == "pantalla_cara" and normal.z > 0.15:
            p_bl = screen_pts[idx[0]]
            p_br = screen_pts[idx[1]]
            p_tr = screen_pts[idx[2]]
            p_tl = screen_pts[idx[3]]

            w_tex = float(face_texture.width())
            h_tex = float(face_texture.height())
            src_quad = QPolygonF([
                QPointF(0, h_tex),
                QPointF(w_tex, h_tex),
                QPointF(w_tex, 0),
                QPointF(0, 0),
            ])
            dst_quad = QPolygonF([p_bl, p_br, p_tr, p_tl])

            transf = QTransform.quadToQuad(src_quad, dst_quad)

            painter.save()
            painter.setTransform(transf, True)
            painter.drawImage(0, 0, face_texture)
            painter.restore()

            painter.setPen(QPen(QColor(0, 45, 110, 160), 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolygon(poly)
        else:
            painter.setPen(QPen(color.darker(112), 0.8))
            painter.setBrush(color)
            painter.drawPolygon(poly)
