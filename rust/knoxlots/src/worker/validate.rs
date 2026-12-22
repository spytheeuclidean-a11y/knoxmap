//! Fast parallel `.tbx` validation matching `tools/validate_tbx.py` (`flaws=False`).

use std::{
    collections::{HashMap, HashSet},
    fs,
    path::Path,
    sync::atomic::{AtomicUsize, Ordering},
};

const MAX_BUILDING_DIMENSION: i32 = 300;
const VALID_ROOF_TYPES: &[&str] = &[
    "FlatTop", "SlopeW", "SlopeN", "SlopeE", "SlopeS", "PeakWE", "PeakNS", "Peak30WE", "Peak30NS",
    "Peak30Quad",
];
const VALID_ROOF_DEPTHS: &[&str] = &[
    "Zero", "Point5", "One", "OnePoint5", "Two", "TwoPoint5", "Three",
];

fn valid_dir(v: Option<&str>) -> bool {
    matches!(v, Some("N" | "W"))
}

fn valid_orient(v: Option<&str>) -> bool {
    matches!(v, Some("W" | "N" | "E" | "S"))
}

fn parse_i32_or(v: Option<&str>, default: i32) -> i32 {
    v.and_then(|s| s.trim().parse::<i32>().ok())
        .unwrap_or(default)
}

fn parse_csv_ints(text: &str) -> Result<Vec<i32>, ()> {
    let mut out = Vec::new();
    for part in text.split([',', '\n', '\r']) {
        let s = part.trim();
        if s.is_empty() {
            continue;
        }
        let n = s.parse::<i32>().map_err(|_| ())?;
        out.push(n);
    }
    Ok(out)
}

pub fn check_tbx(
    path: &Path,
    knoxlots: bool,
    category_enums: &HashMap<String, HashSet<String>>,
) -> Vec<String> {
    let text = match fs::read_to_string(path) {
        Ok(t) => t,
        Err(e) => return vec![format!("could not be read: {e}")],
    };
    let doc = match roxmltree::Document::parse(&text) {
        Ok(d) => d,
        Err(e) => return vec![format!("XML parse error: {e}")],
    };
    let root = doc.root_element();
    if root.tag_name().name() != "building" {
        return vec![format!(
            "root is <{}>, expected <building>",
            root.tag_name().name()
        )];
    }

    let basement = knoxlots
        && path
            .file_name()
            .and_then(|n| n.to_str())
            .is_some_and(|n| n.ends_with("_bsmt.tbx"));

    let mut errs = Vec::new();
    let ver = root.attribute("version");
    if !matches!(ver, Some("1" | "2" | "3" | "4" | "5" | "6" | "7")) {
        errs.push(format!("version={ver:?} outside 1..7"));
    }

    let w = parse_i32_or(root.attribute("width"), 0);
    let h = parse_i32_or(root.attribute("height"), 0);
    if w < 1 || h < 1 || w > MAX_BUILDING_DIMENSION || h > MAX_BUILDING_DIMENSION {
        errs.push(format!("size {w}x{h} outside 1..{MAX_BUILDING_DIMENSION}"));
    }

    let entries: Vec<_> = root
        .children()
        .filter(|c| c.has_tag_name("tile_entry"))
        .collect();
    let furniture: Vec<_> = root
        .children()
        .filter(|c| c.has_tag_name("furniture"))
        .collect();
    let rooms: Vec<_> = root
        .children()
        .filter(|c| c.has_tag_name("room"))
        .collect();

    for (idx, e) in entries.iter().enumerate() {
        let i = idx + 1;
        let cat = e.attribute("category").unwrap_or("");
        let Some(allowed) = category_enums.get(cat) else {
            errs.push(format!("tile_entry {i}: unknown category {cat:?}"));
            continue;
        };
        for t in e.children().filter(|c| c.has_tag_name("tile")) {
            let en = t.attribute("enum").unwrap_or("");
            if !allowed.contains(en) {
                errs.push(format!("tile_entry {i} ({cat}): bad enum {en:?}"));
            }
            if t.attribute("tile").is_none_or(str::is_empty) {
                errs.push(format!("tile_entry {i} ({cat}): empty tile name"));
            }
        }
    }

    for (i, f) in furniture.iter().enumerate() {
        for e in f.children().filter(|c| c.has_tag_name("entry")) {
            let orient = e.attribute("orient");
            if !valid_orient(orient) {
                errs.push(format!("furniture {i}: bad orient {orient:?}"));
            }
            for t in e.children().filter(|c| c.has_tag_name("tile")) {
                if parse_i32_or(t.attribute("x"), -1) < 0 || parse_i32_or(t.attribute("y"), -1) < 0
                {
                    errs.push(format!("furniture {i}: negative tile offset"));
                }
            }
        }
    }

    let check_ref = |errs: &mut Vec<String>, where_s: &str, val: Option<&str>| {
        let Some(v) = val else { return };
        let n = v.trim().parse::<isize>().unwrap_or(-1);
        if n < 0 || n as usize > entries.len() {
            errs.push(format!(
                "{where_s}: tile entry index {n} out of range (have {})",
                entries.len()
            ));
        }
    };

    for attr in [
        "ExteriorWall",
        "ExteriorWallTrim",
        "Door",
        "DoorFrame",
        "Window",
        "Curtains",
        "Shutters",
        "Stairs",
        "RoofCap",
        "RoofSlope",
        "RoofTop",
        "GrimeWall",
    ] {
        check_ref(&mut errs, &format!("building/{attr}"), root.attribute(attr));
    }

    for (i, r) in rooms.iter().enumerate() {
        for attr in [
            "InteriorWall",
            "InteriorWallTrim",
            "Floor",
            "GrimeFloor",
            "GrimeWall",
            "Ceiling",
        ] {
            check_ref(&mut errs, &format!("room {i}/{attr}"), r.attribute(attr));
        }
        if r.attribute("InternalName").is_none_or(str::is_empty) {
            errs.push(format!("room {i}: missing InternalName"));
        }
        let color = r.attribute("Color").unwrap_or("");
        let parts: Vec<_> = color.split_whitespace().collect();
        if parts.len() != 3 || !parts.iter().all(|p| !p.is_empty() && p.bytes().all(|b| b.is_ascii_digit())) {
            errs.push(format!("room {i}: bad Color {color:?}"));
        }
    }

    let floors: Vec<_> = root
        .children()
        .filter(|c| c.has_tag_name("floor"))
        .collect();
    if floors.is_empty() {
        errs.push("missing <floor>".to_string());
        return errs;
    }

    let user_tiles_count = root
        .children()
        .find(|c| c.has_tag_name("user_tiles"))
        .map(|u| u.children().filter(|c| c.has_tag_name("tile")).count())
        .unwrap_or(0);

    let pitched = floors.len() >= 2
        && floors[floors.len() - 2].descendants().any(|r| {
            r.has_tag_name("object")
                && r.attribute("type") == Some("roof")
                && r.attribute("RoofType") != Some("FlatTop")
        });
    let top = floors.len() as isize - if pitched { 3 } else { 2 };

    for (level, floor) in floors.iter().enumerate() {
        let where_s = format!("floor {level}");
        for o in floor.children().filter(|c| c.has_tag_name("object")) {
            let typ = o.attribute("type").unwrap_or("");
            let x = parse_i32_or(o.attribute("x"), -1);
            let y = parse_i32_or(o.attribute("y"), -1);
            if x < 0 || x > w || y < 0 || y > h {
                errs.push(format!(
                    "{where_s}: {typ} at ({x},{y}) outside 0..{w},0..{h}"
                ));
            }
            if matches!(typ, "door" | "window" | "stairs") {
                if !valid_dir(o.attribute("dir")) {
                    errs.push(format!(
                        "{where_s}: {typ} bad dir {:?}",
                        o.attribute("dir")
                    ));
                }
                for attr in ["Tile", "FrameTile", "CurtainsTile", "ShuttersTile"] {
                    check_ref(&mut errs, &format!("{where_s} {typ}/{attr}"), o.attribute(attr));
                }
            }
            if typ == "stairs" {
                let dir = o.attribute("dir");
                if dir == Some("N") && y + 5 > h + 1 {
                    errs.push(format!(
                        "{where_s}: stairs at ({x},{y}) run off the south edge"
                    ));
                }
                if dir == Some("W") && x + 5 > w + 1 {
                    errs.push(format!(
                        "{where_s}: stairs at ({x},{y}) run off the east edge"
                    ));
                }
                if level + 2 >= floors.len() && !basement {
                    errs.push(format!("{where_s}: stairs on the top storey lead nowhere"));
                }
            } else if typ == "furniture" {
                let idx = parse_i32_or(o.attribute("FurnitureTiles"), -1);
                if idx < 0 || idx as usize >= furniture.len() {
                    errs.push(format!(
                        "{where_s}: furniture index {idx} out of range (have {})",
                        furniture.len()
                    ));
                }
                if !valid_orient(o.attribute("orient")) {
                    errs.push(format!(
                        "{where_s}: furniture bad orient {:?}",
                        o.attribute("orient")
                    ));
                }
            } else if typ == "roof" {
                let roof_type = o.attribute("RoofType").unwrap_or("");
                let depth = o.attribute("Depth").unwrap_or("");
                let parapet = roof_type == "FlatTop" && depth == "Point5";
                if parapet {
                    if level as isize != top + 1 {
                        errs.push(format!(
                            "{where_s}: parapet on floor {level}, expected the roof floor {}",
                            top + 1
                        ));
                    }
                } else if roof_type == "FlatTop" {
                    if level as isize > top {
                        errs.push(format!(
                            "{where_s}: flat roof on floor {level}, above the top storey {top}"
                        ));
                    }
                } else if level as isize != top + 1 {
                    errs.push(format!(
                        "{where_s}: {roof_type} roof on floor {level}, expected {}",
                        top + 1
                    ));
                }
                if roof_type == "FlatTop" && depth != "Three" && depth != "Point5" {
                    errs.push(format!(
                        "{where_s}: flat roof Depth {depth:?} compiles to no roof - use Three"
                    ));
                }
                if !VALID_ROOF_TYPES.contains(&roof_type) {
                    errs.push(format!("{where_s}: roof bad RoofType {roof_type:?}"));
                }
                if !VALID_ROOF_DEPTHS.contains(&depth) {
                    errs.push(format!("{where_s}: roof bad Depth {depth:?}"));
                }
                for attr in ["CapTiles", "SlopeTiles", "TopTiles"] {
                    check_ref(&mut errs, &format!("{where_s} roof/{attr}"), o.attribute(attr));
                }
                for attr in ["cappedW", "cappedN", "cappedE", "cappedS"] {
                    if !matches!(o.attribute(attr), Some("true" | "false")) {
                        errs.push(format!(
                            "{where_s}: roof bad {attr}={:?}",
                            o.attribute(attr)
                        ));
                    }
                }
                let rw = parse_i32_or(o.attribute("width"), 0);
                let rh = parse_i32_or(o.attribute("height"), 0);
                if rw <= 0 || rh <= 0 || x + rw > w || y + rh > h {
                    errs.push(format!(
                        "{where_s}: roof {rw}x{rh} at ({x},{y}) does not fit {w}x{h}"
                    ));
                }
            } else if typ == "wall" {
                let length = parse_i32_or(o.attribute("length"), 0);
                let dir = o.attribute("dir");
                if !valid_dir(dir) {
                    errs.push(format!("{where_s}: wall bad dir {dir:?}"));
                }
                if !(1..=MAX_BUILDING_DIMENSION).contains(&length) {
                    errs.push(format!("{where_s}: wall length {length}"));
                } else {
                    let limit = if dir == Some("W") { w } else { h } + 1;
                    let end = if dir == Some("W") { x + length } else { y + length };
                    if end > limit {
                        errs.push(format!(
                            "{where_s}: wall of {length} at ({x},{y}) runs off the building"
                        ));
                    }
                }
                for (attr, cat) in [("Tile", "exterior_walls"), ("InteriorTile", "interior_walls")] {
                    check_ref(&mut errs, &format!("{where_s} wall/{attr}"), o.attribute(attr));
                    let n = parse_i32_or(o.attribute(attr), 0);
                    if n > 0 && (n as usize) <= entries.len() {
                        let actual = entries[n as usize - 1].attribute("category").unwrap_or("");
                        if actual != cat {
                            errs.push(format!("{where_s}: wall {attr} is {actual}, not {cat}"));
                        }
                    }
                }
            } else if typ == "hole" && knoxlots {
                // Allowed in knoxlots mode
            } else if !matches!(typ, "door" | "window" | "stairs") {
                errs.push(format!("{where_s}: unknown object type {typ:?}"));
            }
        }

        for layer in floor.children().filter(|c| c.has_tag_name("tiles")) {
            let l_name = layer.attribute("layer").unwrap_or("");
            let expected = (w.max(0) as usize + 1) * (h.max(0) as usize + 1);
            match parse_csv_ints(layer.text().unwrap_or("")) {
                Ok(vals) => {
                    if vals.len() != expected {
                        errs.push(format!(
                            "{where_s}: <tiles {l_name}> has {} values, expected {expected}",
                            vals.len()
                        ));
                    }
                    if vals.iter().any(|&v| v < 0 || v as usize > user_tiles_count) {
                        errs.push(format!("{where_s}: <tiles {l_name}> index out of range"));
                    }
                }
                Err(()) => {
                    errs.push(format!("{where_s}: <tiles {l_name}> has non-integer value"));
                }
            }
        }

        let Some(grid) = floor.children().find(|c| c.has_tag_name("rooms")) else {
            errs.push(format!("{where_s}: missing or empty <rooms>"));
            continue;
        };
        let grid_text = grid.text().unwrap_or("");
        if grid_text.trim().is_empty() {
            errs.push(format!("{where_s}: missing or empty <rooms>"));
            continue;
        }
        let expected = w.max(0) as usize * h.max(0) as usize;
        match parse_csv_ints(grid_text) {
            Ok(vals) => {
                if vals.len() != expected {
                    errs.push(format!(
                        "{where_s}: <rooms> has {} values, expected {expected}",
                        vals.len()
                    ));
                }
                for v in vals {
                    if v < 0 || v as usize > rooms.len() {
                        errs.push(format!(
                            "{where_s}: <rooms> index {v} out of range (have {} rooms)",
                            rooms.len()
                        ));
                        break;
                    }
                }
            }
            Err(()) => {
                errs.push(format!("{where_s}: <rooms> has non-integer value"));
            }
        }
    }

    errs
}

pub fn run_check_lots(job_path: &str) -> Result<(), String> {
    let input = fs::read_to_string(job_path).map_err(|e| e.to_string())?;
    let doc = roxmltree::Document::parse(&input).map_err(|e| e.to_string())?;
    let job = doc.root_element();
    if job.tag_name().name() != "check_lots" {
        return Err(format!("expected <check_lots>, got <{}>", job.tag_name().name()));
    }
    let out_path = job.attribute("out").ok_or("missing out attribute")?;
    let knoxlots = job.attribute("knoxlots") == Some("1");
    let threads = job
        .attribute("threads")
        .and_then(|s| s.parse::<usize>().ok())
        .filter(|&n| n > 0)
        .unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()));

    let mut category_enums: HashMap<String, HashSet<String>> = HashMap::new();
    for cat in job.children().filter(|c| c.has_tag_name("category")) {
        let name = cat.attribute("name").unwrap_or("").to_string();
        let set: HashSet<String> = cat
            .text()
            .unwrap_or("")
            .split_whitespace()
            .map(ToString::to_string)
            .collect();
        category_enums.insert(name, set);
    }

    let files: Vec<&str> = job
        .children()
        .filter(|c| c.has_tag_name("file"))
        .filter_map(|f| f.attribute("path"))
        .collect();

    let mut results: Vec<Vec<String>> = vec![Vec::new(); files.len()];
    let next = AtomicUsize::new(0);
    let results_ptr = results.as_mut_ptr() as usize;

    std::thread::scope(|scope| {
        for _ in 0..threads.min(files.len().max(1)) {
            scope.spawn(|| loop {
                let i = next.fetch_add(1, Ordering::Relaxed);
                let Some(&p) = files.get(i) else { break };
                let errs = check_tbx(Path::new(p), knoxlots, &category_enums);
                // Safety: each index `i` is claimed by at most one thread.
                unsafe {
                    let slot = (results_ptr as *mut Vec<String>).add(i);
                    *slot = errs;
                }
            });
        }
    });

    let mut out = String::new();
    for errs in results {
        let line: Vec<String> = errs
            .into_iter()
            .map(|e| e.replace(['\t', '\n', '\r'], " "))
            .collect();
        out.push_str(&line.join("\t"));
        out.push('\n');
    }
    fs::write(out_path, out).map_err(|e| e.to_string())
}
