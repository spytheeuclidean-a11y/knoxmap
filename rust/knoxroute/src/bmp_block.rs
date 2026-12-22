//! Fast bottom-up BMP block writer for `generator/chunked.py`.

use std::{
    fs::OpenOptions,
    io::{self, Read, Seek, SeekFrom, Write},
};

const MAGIC: &[u8; 4] = b"KBB1";

pub fn write_bmp_block(
    path: &str,
    header_size: u64,
    stride: u64,
    bmp_height: u32,
    bpp: u32,
    x0: u32,
    y0: u32,
    bw: u32,
    bh: u32,
    pixels: &[u8],
) -> io::Result<()> {
    let mut f = OpenOptions::new().read(true).write(true).open(path)?;
    let row_bytes = bw as usize * bpp as usize;
    let mut bgr_row = if bpp == 3 { vec![0u8; row_bytes] } else { Vec::new() };

    for dy in 0..bh {
        let bmp_y = bmp_height - 1 - (y0 + dy);
        let pos = header_size + bmp_y as u64 * stride + x0 as u64 * bpp as u64;
        f.seek(SeekFrom::Start(pos))?;
        let src = &pixels[dy as usize * row_bytes..(dy as usize + 1) * row_bytes];
        if bpp == 3 {
            for (dst, px) in bgr_row.chunks_exact_mut(3).zip(src.chunks_exact(3)) {
                dst[0] = px[2];
                dst[1] = px[1];
                dst[2] = px[0];
            }
            f.write_all(&bgr_row)?;
        } else {
            f.write_all(src)?;
        }
    }
    f.flush()?;
    Ok(())
}

pub fn run() {
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut inp = stdin.lock();
    let mut out = io::BufWriter::new(stdout.lock());

    loop {
        let mut magic = [0u8; 4];
        if inp.read_exact(&mut magic).is_err() {
            break;
        }
        if &magic != MAGIC {
            std::process::exit(2);
        }
        let mut hdr = [0u8; 44];
        if inp.read_exact(&mut hdr).is_err() {
            std::process::exit(2);
        }
        let u32_at = |o: usize| u32::from_le_bytes(hdr[o..o + 4].try_into().unwrap());
        let u64_at = |o: usize| u64::from_le_bytes(hdr[o..o + 8].try_into().unwrap());

        let path_len = u32_at(0) as usize;
        let header_size = u64_at(4);
        let stride = u64_at(12);
        let bmp_height = u32_at(20);
        let bpp = u32_at(24);
        let x0 = u32_at(28);
        let y0 = u32_at(32);
        let bw = u32_at(36);
        let bh = u32_at(40);

        let mut path_buf = vec![0u8; path_len];
        if inp.read_exact(&mut path_buf).is_err() {
            std::process::exit(2);
        }
        let path = String::from_utf8_lossy(&path_buf);

        let data_len = bw as usize * bh as usize * bpp as usize;
        let mut pixels = vec![0u8; data_len];
        if inp.read_exact(&mut pixels).is_err() {
            std::process::exit(2);
        }

        let ok = write_bmp_block(
            &path,
            header_size,
            stride,
            bmp_height,
            bpp,
            x0,
            y0,
            bw,
            bh,
            &pixels,
        )
        .is_ok();

        let reply = [b'K', b'B', b'B', b'1', if ok { 1 } else { 0 }];
        if out.write_all(&reply).and_then(|_| out.flush()).is_err() {
            break;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::write_bmp_block;
    use std::fs;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn writes_24bit_block_bottom_up_as_bgr() {
        let nonce = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let path = std::env::temp_dir().join(format!("knoxroute_bmp_block_{nonce}.bmp"));
        // 2x2 24-bit BMP: header=54, stride=8, total=54+16=70
        fs::write(&path, vec![0u8; 70]).unwrap();
        // Top-down RGB block: (0,0)=red, (1,0)=green, (0,1)=blue, (1,1)=white
        let pixels = [255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255];
        write_bmp_block(path.to_str().unwrap(), 54, 8, 2, 3, 0, 0, 2, 2, &pixels).unwrap();
        let data = fs::read(&path).unwrap();
        // bmp_y=0 (y=1): blue, white
        assert_eq!(&data[54..60], &[255, 0, 0, 255, 255, 255]);
        // bmp_y=1 (y=0): red, green
        assert_eq!(&data[62..68], &[0, 0, 255, 0, 255, 0]);
        let _ = fs::remove_file(&path);
    }
}
