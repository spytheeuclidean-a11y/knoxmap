//! A map placed west or north of cell 0 has lots named like `-1_4.lotheader`.
//! export must turn them into cell sources and compile must make them again.

use knoxlots::header::{Header, Room, CHUNK_VALUES};
use knoxlots::kcell::KCell;
use knoxlots::pack::{Pack, Rec};
use std::fs;
use std::process::Command;

const BIN: &str = env!("CARGO_BIN_EXE_knoxlots");

fn run(args: &[&str]) -> std::process::Output {
    Command::new(BIN).args(args).output().expect("knoxlots runs")
}

#[test]
fn negative_cell_exports_and_compiles_back() {
    let root = std::env::temp_dir().join(format!("knoxlots_negative_{}", std::process::id()));
    let (lots, src, out) = (root.join("lots"), root.join("src"), root.join("out"));
    let _ = fs::remove_dir_all(&root);
    fs::create_dir_all(&lots).unwrap();

    let header = Header {
        version: 1,
        tiles: vec!["blends_natural_01_0".into()],
        field_a: 8,
        field_b: 8,
        min_z: 0,
        max_z: 0,
        rooms: vec![Room { name: "shed".into(), z: 0, rects: vec![[2, 2, 3, 3]], objects: vec![] }],
        buildings: vec![vec![0]],
        chunk_values: vec![0; CHUNK_VALUES],
    };
    let chunk = vec![Rec::Square(vec![0xFFFF_FFFF, 0]), Rec::Skip(63)];
    let pack = Pack { version: 1, chunks: vec![chunk; 32 * 32] };
    fs::write(lots.join("-1_4.lotheader"), header.write()).unwrap();
    fs::write(lots.join("world_-1_4.lotpack"), pack.write()).unwrap();

    let e = run(&["export", lots.to_str().unwrap(), src.to_str().unwrap(), "--keep-zombie"]);
    assert!(e.status.success(), "export: {}", String::from_utf8_lossy(&e.stderr));
    let k = KCell::parse(&fs::read(src.join("cell_-1_4.kcell")).unwrap()).unwrap();
    assert_eq!((k.cell_x, k.cell_y), (-1, 4));

    let c = run(&["compile", src.to_str().unwrap(), out.to_str().unwrap(), "--threads", "1"]);
    assert!(c.status.success(), "compile: {}", String::from_utf8_lossy(&c.stderr));
    assert_eq!(fs::read(out.join("-1_4.lotheader")).unwrap(), header.write());
    assert_eq!(fs::read(out.join("world_-1_4.lotpack")).unwrap(), pack.write());
    let _ = fs::remove_dir_all(&root);
}

#[test]
fn cell_numbers_keep_their_old_bytes() {
    // i32 and the old u32 are the same little-endian bytes for 0 and up, so
    // every cell source written before this still reads the same.
    let header = Header {
        version: 1, tiles: vec![], field_a: 8, field_b: 8, min_z: 0, max_z: 0,
        rooms: vec![], buildings: vec![], chunk_values: vec![0; CHUNK_VALUES],
    };
    let pack = Pack { version: 1, chunks: vec![vec![Rec::Skip(64)]; 32 * 32] };
    let k = knoxlots::compile::export_cell(83, 2, &header, &pack, false).unwrap();
    let bytes = k.write().unwrap();
    assert_eq!(&bytes[8..16], &[83, 0, 0, 0, 2, 0, 0, 0]);
}
