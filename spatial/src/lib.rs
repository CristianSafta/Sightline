//! Narrow synchronous WebAssembly bridge for Auki Labs' PnPLab.
//! Inputs are rectangle dimensions, pinhole intrinsics and image corners.
//! The only output is an OpenGL camera pose in shelf-local coordinates.
use pnp_core::{
    solve_pnp_camera_pose, Camera, Landmark, LandmarkObservation, SolvePnpMethod, Vector2, Vector3,
};
use std::cell::Cell;

thread_local! {
    static RESULT: Cell<Option<[f64; 7]>> = const { Cell::new(None) };
}

fn estimate(
    size: [f64; 2],
    intrinsics: [f64; 4],
    pixels: [[f64; 2]; 4],
    method: SolvePnpMethod,
) -> Option<[f64; 7]> {
    let [width, height] = size;
    let [fx, fy, cx, cy] = intrinsics;
    if size
        .iter()
        .chain(&intrinsics)
        .chain(pixels.iter().flatten())
        .any(|v| !v.is_finite())
        || width <= 0.0
        || height <= 0.0
        || fx <= 0.0
        || fy <= 0.0
    {
        return None;
    }
    let camera = Camera::pinhole(fx, fy, cx, cy).ok()?;
    // Top-left, top-right, bottom-right, bottom-left. +Y points up, +Z toward the aisle.
    let world = [[0., height], [width, height], [width, 0.], [0., 0.]];
    let marks = std::array::from_fn::<_, 4, _>(|i| Landmark {
        id: i.to_string(),
        position: Vector3::new(world[i][0], world[i][1], 0.),
    });
    let observations = std::array::from_fn::<_, 4, _>(|i| LandmarkObservation {
        id: i.to_string(),
        position: Vector2::new(pixels[i][0], pixels[i][1]),
    });
    let result = solve_pnp_camera_pose(&marks, &observations, &camera, method).ok()?;
    let t = result.position;
    let q = result.rotation.normalize();
    let out = [t.x, t.y, t.z, q.x, q.y, q.z, q.w];
    if t.z <= 0.0 || out.iter().any(|v| !v.is_finite()) {
        return None;
    }
    Some(out)
}

/// Scalar-only ABI. No raw pointers cross the browser boundary. Check the
/// returned flag and read all components before starting the next solve.
#[no_mangle]
pub extern "C" fn fit(
    w: f64,
    h: f64,
    fx: f64,
    fy: f64,
    cx: f64,
    cy: f64,
    u0: f64,
    v0: f64,
    u1: f64,
    v1: f64,
    u2: f64,
    v2: f64,
    u3: f64,
    v3: f64,
    variant: u32,
) -> u32 {
    RESULT.with(|slot| slot.set(None));
    let method = match variant {
        0 => SolvePnpMethod::Iterative,
        1 => SolvePnpMethod::SQPnP,
        2 => SolvePnpMethod::EPnP,
        _ => return 0,
    };
    let pose = estimate(
        [w, h],
        [fx, fy, cx, cy],
        [[u0, v0], [u1, v1], [u2, v2], [u3, v3]],
        method,
    );
    RESULT.with(|slot| slot.set(pose));
    pose.is_some() as u32
}

#[no_mangle]
pub extern "C" fn component(index: u32) -> f64 {
    RESULT.with(|slot| {
        slot.get()
            .and_then(|p| p.get(index as usize).copied())
            .unwrap_or(f64::NAN)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn solve_rendered_corners() {
        let pixels = [
            [0.327143, 0.16213],
            [0.928844, 0.198769],
            [0.904024, 0.8847],
            [0.334893, 0.69512],
        ]
        .map(|[u, v]| [u * 1280., v * 720.]);
        let f = 1280. * 46.5 / 36.;
        let mut best = f64::INFINITY;
        for method in [
            SolvePnpMethod::Iterative,
            SolvePnpMethod::SQPnP,
            SolvePnpMethod::EPnP,
        ] {
            if let Some(p) = estimate([1.44, 0.76], [f, f, 640., 360.], pixels, method) {
                let e = (p[0] - 2.04).hypot(p[1] - 0.92).hypot(p[2] - 2.485);
                eprintln!("{method:?} {p:?} position error {e} m");
                best = best.min(e);
            }
        }
        assert!(best < 0.0001);
    }

    #[test]
    fn failed_solve_never_returns_previous_data() {
        RESULT.with(|slot| slot.set(Some([1.; 7])));
        assert_eq!(component(2), 1.);
        assert!(component(9).is_nan());
        assert_eq!(
            fit(0., 1., 1., 1., 1., 1., 1., 1., 1., 1., 1., 1., 1., 1., 0),
            0
        );
        assert!(component(2).is_nan());
    }
}
