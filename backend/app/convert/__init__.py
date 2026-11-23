"""Real, offline 2D vector (DXF/SVG) to 3D solid conversion.

This package parses vector entities, builds dimensionally-correct meshes by
extrusion or revolution, verifies the resulting bounding box, and exports OBJ,
GLB and STL. Raster input is deliberately rejected: it cannot be converted
metrically without an external, approximate service.
"""
