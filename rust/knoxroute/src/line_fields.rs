//! Polyline distance and tangent-bearing fields for `generator/roadgraph/snap.py`.

use std::io::{self, Read, Write};

const MAGIC: &[u8; 4] = b"KLF1";

struct Seg {
    ax: f64,
    ay: f64,
    bx: f64,
    by: f64,
    dx: f64,
    dy: f64,
    len_sq: f64,
    len: f64,
    cum_start: f64,
    min_x: f64,
    max_x: f64,
    min_y: f64,
    max_y: f64,
}

fn interpolate(segs: &[Seg], total_len: f64, d: f64) -> (f64, f64) {
    if segs.is_empty() {
        return (0.0, 0.0);
    }
    if d <= 0.0 {
        return (segs[0].ax, segs[0].ay);
    }
    if d >= total_len {
        let last = &segs[segs.len() - 1];
        return (last.bx, last.by);
    }
    // Binary search for the segment containing `d`.
    let idx = segs
        .partition_point(|s| s.cum_start + s.len < d)
        .min(segs.len() - 1);
    let s = &segs[idx];
    let t = if s.len > 0.0 {
        ((d - s.cum_start) / s.len).clamp(0.0, 1.0)
    } else {
        0.0
    };
    (s.ax + t * s.dx, s.ay + t * s.dy)
}

pub fn compute_fields(
    x0: i32,
    y0: i32,
    w: usize,
    h: usize,
    far: f64,
    pts: &[(f64, f64)],
) -> (Vec<f64>, Vec<f64>) {
    let n = w * h;
    let mut dist = vec![f64::INFINITY; n];
    let mut way = vec![0.0f64; n];
    if pts.len() < 2 || n == 0 {
        return (dist, way);
    }

    let mut segs = Vec::with_capacity(pts.len() - 1);
    let mut cum = 0.0f64;
    for pair in pts.windows(2) {
        let (ax, ay) = pair[0];
        let (bx, by) = pair[1];
        let dx = bx - ax;
        let dy = by - ay;
        let len_sq = dx * dx + dy * dy;
        let len = len_sq.sqrt();
        segs.push(Seg {
            ax,
            ay,
            bx,
            by,
            dx,
            dy,
            len_sq,
            len,
            cum_start: cum,
            min_x: ax.min(bx),
            max_x: ax.max(bx),
            min_y: ay.min(by),
            max_y: ay.max(by),
        });
        cum += len;
    }
    let total_len = cum;
    let cut = far + 2.0;
    let cut_sq = cut * cut;
    let mut active: Vec<&Seg> = Vec::with_capacity(segs.len());

    for ry in 0..h {
        let py = (y0 + ry as i32) as f64;
        active.clear();
        for s in &segs {
            if py >= s.min_y - cut && py <= s.max_y + cut {
                active.push(s);
            }
        }
        if active.is_empty() {
            continue;
        }
        let row_off = ry * w;
        for rx in 0..w {
            let px = (x0 + rx as i32) as f64;
            let mut best_d2 = f64::INFINITY;
            let mut best_along = 0.0f64;
            for s in &active {
                if px < s.min_x - cut || px > s.max_x + cut {
                    continue;
                }
                let (d2, t) = if s.len_sq > 0.0 {
                    let t = (((px - s.ax) * s.dx + (py - s.ay) * s.dy) / s.len_sq).clamp(0.0, 1.0);
                    let cx = s.ax + t * s.dx - px;
                    let cy = s.ay + t * s.dy - py;
                    (cx * cx + cy * cy, t)
                } else {
                    let cx = s.ax - px;
                    let cy = s.ay - py;
                    (cx * cx + cy * cy, 0.0)
                };
                if d2 < best_d2 {
                    best_d2 = d2;
                    best_along = s.cum_start + t * s.len;
                }
            }
            if best_d2 <= cut_sq {
                let idx = row_off + rx;
                dist[idx] = best_d2.sqrt();
                let (p0x, p0y) = interpolate(&segs, total_len, (best_along - 2.0).max(0.0));
                let (p1x, p1y) = interpolate(&segs, total_len, (best_along + 2.0).min(total_len));
                way[idx] = (p1y - p0y).atan2(p1x - p0x).to_degrees().rem_euclid(360.0);
            }
        }
    }

    (dist, way)
}

pub fn run() {
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut inp = stdin.lock();
    let mut out = io::BufWriter::new(stdout.lock());

    loop {
        let mut hdr = [0u8; 32];
        if inp.read_exact(&mut hdr).is_err() {
            break;
        }
        if &hdr[..4] != MAGIC {
            std::process::exit(2);
        }
        let i32_at = |o: usize| i32::from_le_bytes(hdr[o..o + 4].try_into().unwrap());
        let u32_at = |o: usize| u32::from_le_bytes(hdr[o..o + 4].try_into().unwrap());
        let f64_at = |o: usize| f64::from_le_bytes(hdr[o..o + 8].try_into().unwrap());

        let x0 = i32_at(4);
        let y0 = i32_at(8);
        let w = u32_at(12) as usize;
        let h = u32_at(16) as usize;
        let far = f64_at(20);
        let n_pts = u32_at(28) as usize;

        let mut pts_buf = vec![0u8; n_pts * 16];
        if inp.read_exact(&mut pts_buf).is_err() {
            std::process::exit(2);
        }
        let mut pts = Vec::with_capacity(n_pts);
        for c in pts_buf.chunks_exact(16) {
            let px = f64::from_le_bytes(c[0..8].try_into().unwrap());
            let py = f64::from_le_bytes(c[8..16].try_into().unwrap());
            pts.push((px, py));
        }

        let (dist, way) = compute_fields(x0, y0, w, h, far, &pts);
        let mut reply = Vec::with_capacity(4 + (dist.len() + way.len()) * 8);
        reply.extend_from_slice(MAGIC);
        for v in dist {
            reply.extend_from_slice(&v.to_le_bytes());
        }
        for v in way {
            reply.extend_from_slice(&v.to_le_bytes());
        }
        if out.write_all(&reply).and_then(|_| out.flush()).is_err() {
            break;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::compute_fields;

    #[test]
    fn horizontal_line_distance_and_bearing() {
        let (dist, way) = compute_fields(0, 0, 5, 5, 1.5, &[(0.0, 2.0), (4.0, 2.0)]);
        // (2, 2) is on the line: dist=0, way=0 deg (east)
        assert!((dist[2 * 5 + 2] - 0.0).abs() < 1e-12);
        assert!((way[2 * 5 + 2] - 0.0).abs() < 1e-12);
        // (2, 3) is 1.0 away
        assert!((dist[3 * 5 + 2] - 1.0).abs() < 1e-12);
        // (2, 0) is 2.0 away (<= far + 2.0 = 3.5)
        assert!((dist[0 * 5 + 2] - 2.0).abs() < 1e-12);
    }
}
