//! Auki QR Lab adapter for four fixed paper markers. No arbitrary payloads
//! or image data are returned to the caller. One input, one scan, one worker.
use qr_lab::{image::Gray8View, Scanner, ScannerConfig};
use std::cell::RefCell;

const LABELS: [&str; 4] = ["SL1:TL", "SL1:TR", "SL1:BR", "SL1:BL"];
type Quad = [[f64; 2]; 4];

#[derive(Default)]
struct Scan {
    input: Vec<u8>,
    corners: [Option<Quad>; 4],
    duplicates: u32,
}

impl Scan {
    fn clear(&mut self) {
        self.input.fill(0);
        self.input.clear();
        self.corners = [None; 4];
        self.duplicates = 0;
    }

    fn record(&mut self, label: &str, quad: Quad) {
        if let Some(i) = LABELS.iter().position(|key| *key == label) {
            if self.corners[i].is_some() {
                self.duplicates |= 1 << i;
            }
            self.corners[i] = Some(quad);
        }
    }
}

thread_local! {static STATE: RefCell<Scan>=RefCell::new(Scan::default());}

fn allowed(width: usize, height: usize) -> bool {
    (96..=1920).contains(&width) && (96..=1920).contains(&height)
}

/// The JS host writes a single grayscale buffer before calling scan().
#[no_mangle]
pub extern "C" fn reserve_image(width: usize, height: usize) -> *mut u8 {
    STATE.with(|state| {
        let mut s = state.borrow_mut();
        s.clear();
        if !allowed(width, height) {
            return std::ptr::null_mut();
        }
        s.input.resize(width * height, 0);
        s.input.as_mut_ptr()
    })
}

#[no_mangle]
pub extern "C" fn scan(width: usize, height: usize) -> u32 {
    STATE.with(|state| {
        let mut s = state.borrow_mut();
        if !allowed(width, height) || width * height != s.input.len() {
            s.clear();
            return 0;
        }
        let frame =
            Gray8View::new(&s.input, width, height, width).expect("checked grayscale buffer");
        let mut config = ScannerConfig::robust_fast();
        config.options.refine = true;
        config.options.max_working_dim = 0;
        let result = Scanner::new(config).scan(&frame);
        s.clear();
        for item in result.codes {
            let points = item.refined_corners_source.unwrap_or(item.corners_source);
            s.record(&item.code.payload, points);
        }
        let mask = s
            .corners
            .iter()
            .enumerate()
            .fold(0u32, |m, (i, code)| m | ((code.is_some() as u32) << i));
        mask | (s.duplicates << 4)
    })
}

#[no_mangle]
pub extern "C" fn read_corner(tag: usize, corner: usize, axis: usize) -> f64 {
    STATE.with(|state| {
        state
            .borrow()
            .corners
            .get(tag)
            .and_then(|q| q.as_ref())
            .and_then(|v| v.get(corner))
            .and_then(|p| p.get(axis))
            .copied()
            .unwrap_or(f64::NAN)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn scope() {
        let mut s = Scan::default();
        let q = [[0., 0.]; 4];
        s.record("unrelated data", q);
        assert!(s.corners.iter().all(Option::is_none));
        s.record("SL1:BR", q);
        assert!(s.corners[2].is_some());
        s.record("SL1:BR", q);
        assert_eq!(s.duplicates, 4);
        s.clear();
        assert_eq!(s.duplicates, 0);
    }
    #[test]
    fn bad_frames() {
        assert!(reserve_image(0, 64).is_null());
        assert!(reserve_image(1280, 720).is_null() == false);
        assert_eq!(scan(1280, 400), 0);
        assert!(read_corner(0, 0, 0).is_nan());
    }
}
