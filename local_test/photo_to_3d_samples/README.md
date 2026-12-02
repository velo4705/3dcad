# Synthetic calibrated photo set

Eight textured-cube views generated with known camera poses.

- Azimuths: `0,45,90,135,180,225,270,315`
- Focal length: `500`
- Elevation: `15`
- Radius: `3.5`
- Ground truth: cube with extents `1.0 × 1.0 × 1.0`

Use this set to verify the Photo to 3D pipeline without taking real photos.

Select all eight PNG files, keep the auto-generated azimuths, set quality to
Medium or High, and click **Reconstruct 3D**. Expected result: watertight mesh,
approximate extents slightly above `1.0`.
