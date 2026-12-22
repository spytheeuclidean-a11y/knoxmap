//! Fast `.pzw` reference extraction and coordinate repair matching `knoxbuild/repair.py`.

use std::{
    collections::{BTreeMap, HashMap, HashSet},
    fs,
    path::Path,
};

const CELL: i64 = 300;

fn parse_world_size(text: &str) -> Option<(i64, i64)> {
    let start = text.find("<world")?;
    let rest = &text[start..];
    let end = rest.find('>')?;
    let tag = &rest[..end];
    let w = extract_attr(tag, "width")?.parse::<i64>().ok()?;
    let h = extract_attr(tag, "height")?.parse::<i64>().ok()?;
    Some((w, h))
}

fn extract_attr<'a>(s: &'a str, key: &str) -> Option<&'a str> {
    let bytes = s.as_bytes();
    let kbytes = key.as_bytes();
    let mut i = 0;
    while i + kbytes.len() + 2 <= bytes.len() {
        if &bytes[i..i + kbytes.len()] == kbytes
            && bytes[i + kbytes.len()] == b'='
            && bytes[i + kbytes.len() + 1] == b'"'
            && (i == 0 || !bytes[i - 1].is_ascii_alphanumeric() && bytes[i - 1] != b'_')
        {
            let vstart = i + kbytes.len() + 2;
            if let Some(vend) = s[vstart..].find('"') {
                return Some(&s[vstart..vstart + vend]);
            }
        }
        i += 1;
    }
    None
}

fn replace_attr_first(body: &str, key: &str, new_val: i64) -> String {
    let bytes = body.as_bytes();
    let kbytes = key.as_bytes();
    let mut i = 0;
    while i + kbytes.len() + 2 <= bytes.len() {
        if &bytes[i..i + kbytes.len()] == kbytes
            && bytes[i + kbytes.len()] == b'='
            && bytes[i + kbytes.len() + 1] == b'"'
            && (i == 0 || !bytes[i - 1].is_ascii_alphanumeric() && bytes[i - 1] != b'_')
        {
            let vstart = i + kbytes.len() + 2;
            if let Some(vend) = body[vstart..].find('"') {
                let mut out = String::with_capacity(body.len() + 8);
                out.push_str(&body[..vstart]);
                out.push_str(&new_val.to_string());
                out.push_str(&body[vstart + vend..]);
                return out;
            }
        }
        i += 1;
    }
    body.to_string()
}

fn match_cell_open(line: &str) -> Option<(&str, i64, i64, &str)> {
    let trimmed_start = line.trim_start();
    let indent_len = line.len() - trimmed_start.len();
    let indent = &line[..indent_len];
    let rest_after_open = trimmed_start.strip_prefix("<cell ")?;
    let after_x = rest_after_open.strip_prefix("x=\"")?;
    let x_end = after_x.find('"')?;
    let cx = after_x[..x_end].parse::<i64>().ok()?;
    let after_x_q = after_x[x_end + 1..].strip_prefix(" y=\"")?;
    let y_end = after_x_q.find('"')?;
    let cy = after_x_q[..y_end].parse::<i64>().ok()?;
    let after_y_q = &after_x_q[y_end + 1..];
    let gt_pos = after_y_q.rfind('>')?;
    if !after_y_q[gt_pos + 1..].trim().is_empty() {
        return None;
    }
    Some((indent, cx, cy, &after_y_q[..gt_pos]))
}

fn match_entry(line: &str) -> Option<(&str, &str, &str)> {
    let trimmed_start = line.trim_start();
    let indent_len = line.len() - trimmed_start.len();
    let indent = &line[..indent_len];
    let (kind, after) = if let Some(a) = trimmed_start.strip_prefix("<lot") {
        ("lot", a)
    } else if let Some(a) = trimmed_start.strip_prefix("<object") {
        ("object", a)
    } else {
        return None;
    };
    if let Some(first) = after.as_bytes().first() {
        if first.is_ascii_alphanumeric() || *first == b'_' {
            return None;
        }
    }
    let trimmed_end = after.trim_end();
    let body = trimmed_end.strip_suffix("/>")?;
    Some((indent, kind, body))
}

pub fn run_pzw_refs(pzw_path: &str, out_path: &str) -> Result<(), String> {
    let raw = fs::read(pzw_path).map_err(|e| e.to_string())?;
    let text = String::from_utf8_lossy(&raw);
    let mut seen = HashSet::new();
    let mut out = String::new();
    let mut in_cell = false;

    for line in text.lines() {
        if let Some((_, _, _, rest)) = match_cell_open(line) {
            in_cell = !rest.trim_end().ends_with('/');
            continue;
        }
        if in_cell {
            if line.trim() == "</cell>" {
                in_cell = false;
                continue;
            }
            if let Some((_, "lot", body)) = match_entry(line) {
                let r = extract_attr(body, "map").unwrap_or("");
                if seen.insert(r.to_string()) {
                    out.push_str(r);
                    out.push('\n');
                }
            }
        }
    }
    fs::write(out_path, out).map_err(|e| e.to_string())
}

struct CellBlock<'a> {
    indent: &'a str,
    rest: String,
    entries: Vec<Entry<'a>>,
}

enum Entry<'a> {
    Raw(&'a str),
    Item {
        indent: &'a str,
        kind: &'a str,
        body: String,
    },
}

pub fn run_repair_pzw(job_path: &str) -> Result<(), String> {
    let job_text = fs::read_to_string(job_path).map_err(|e| e.to_string())?;
    let doc = roxmltree::Document::parse(&job_text).map_err(|e| e.to_string())?;
    let job = doc.root_element();
    if job.tag_name().name() != "repair_pzw" {
        return Err(format!("expected <repair_pzw>, got <{}>", job.tag_name().name()));
    }
    let pzw_path = job.attribute("pzw").ok_or("missing pzw attribute")?;
    let out_path = job.attribute("out").ok_or("missing out attribute")?;

    let mut checked: HashMap<String, Vec<String>> = HashMap::new();
    for c in job.children().filter(|c| c.has_tag_name("checked")) {
        let r = c.attribute("ref").unwrap_or("").to_string();
        let errs: Vec<String> = c
            .children()
            .filter(|e| e.has_tag_name("err"))
            .map(|e| e.text().unwrap_or("").to_string())
            .collect();
        checked.insert(r, errs);
    }

    let raw = fs::read(pzw_path).map_err(|e| e.to_string())?;
    let text = String::from_utf8_lossy(&raw);
    let newline = if text.contains("\r\n") { "\r\n" } else { "\n" };

    let Some((width, height)) = parse_world_size(&text) else {
        fs::write(out_path, "changed=0\nmoved=0\n").map_err(|e| e.to_string())?;
        return Ok(());
    };

    let mut head: Vec<&str> = Vec::new();
    let mut tail: Vec<&str> = Vec::new();
    let mut cells: HashMap<(i64, i64), CellBlock<'_>> = HashMap::new();
    let mut order: Vec<(i64, i64)> = Vec::new();
    let mut current: Option<(i64, i64)> = None;
    let mut seen_cell = false;

    for line in text.split('\n').map(|l| l.strip_suffix('\r').unwrap_or(l)) {
        if let Some((indent, cx, cy, rest_raw)) = match_cell_open(line) {
            seen_cell = true;
            let key = (cx, cy);
            let trimmed_r = rest_raw.trim_end();
            let empty = trimmed_r.ends_with('/');
            let rest = if empty {
                trimmed_r[..trimmed_r.len() - 1].trim_end().to_string()
            } else {
                rest_raw.to_string()
            };
            if !cells.contains_key(&key) {
                cells.insert(
                    key,
                    CellBlock {
                        indent,
                        rest,
                        entries: Vec::new(),
                    },
                );
                order.push(key);
            }
            current = if empty { None } else { Some(key) };
            continue;
        }
        if let Some(cur) = current {
            if line.trim() == "</cell>" {
                current = None;
                continue;
            }
            if let Some((indent, kind, body)) = match_entry(line) {
                cells.get_mut(&cur).unwrap().entries.push(Entry::Item {
                    indent,
                    kind,
                    body: body.to_string(),
                });
            } else {
                cells.get_mut(&cur).unwrap().entries.push(Entry::Raw(line));
            }
            continue;
        }
        if seen_cell {
            tail.push(line);
        } else {
            head.push(line);
        }
    }
    // `split('\n')` yields a trailing empty slice if the file ended with `\n`.
    if text.ends_with('\n') {
        if seen_cell {
            if tail.last() == Some(&"") {
                tail.pop();
            }
        } else if head.last() == Some(&"") {
            head.pop();
        }
    }

    let base = Path::new(pzw_path).parent().unwrap_or_else(|| Path::new("."));
    let on_map = |cx: i64, cy: i64| cx >= 0 && cx < width && cy >= 0 && cy < height;

    let mut placed: BTreeMap<(i64, i64), Vec<Entry<'_>>> = BTreeMap::new();
    for &k in &order {
        placed.insert(k, Vec::new());
    }

    let mut moved: usize = 0;
    let mut dropped: Vec<(String, String)> = Vec::new();

    for &key in &order {
        let (cx, cy) = key;
        let entries = std::mem::take(&mut cells.get_mut(&key).unwrap().entries);
        for entry in entries {
            match entry {
                Entry::Raw(line) => {
                    if on_map(cx, cy) {
                        placed.get_mut(&key).unwrap().push(Entry::Raw(line));
                    }
                }
                Entry::Item {
                    indent,
                    kind,
                    mut body,
                } => {
                    let map_attr = extract_attr(&body, "map");
                    let group_attr = extract_attr(&body, "group");
                    let label = map_attr
                        .filter(|s| !s.is_empty())
                        .or(group_attr.filter(|s| !s.is_empty()))
                        .unwrap_or(kind)
                        .to_string();

                    let x = match extract_attr(&body, "x") {
                        Some(s) => match s.parse::<i64>() {
                            Ok(v) => v,
                            Err(_) => {
                                dropped.push((label, "coordinates are not numbers".into()));
                                continue;
                            }
                        },
                        None => 0,
                    };
                    let y = match extract_attr(&body, "y") {
                        Some(s) => match s.parse::<i64>() {
                            Ok(v) => v,
                            Err(_) => {
                                dropped.push((label, "coordinates are not numbers".into()));
                                continue;
                            }
                        },
                        None => 0,
                    };
                    let w = match extract_attr(&body, "width") {
                        Some(s) => match s.parse::<i64>() {
                            Ok(v) => v,
                            Err(_) => {
                                dropped.push((label, "coordinates are not numbers".into()));
                                continue;
                            }
                        },
                        None => 1,
                    };
                    let h = match extract_attr(&body, "height") {
                        Some(s) => match s.parse::<i64>() {
                            Ok(v) => v,
                            Err(_) => {
                                dropped.push((label, "coordinates are not numbers".into()));
                                continue;
                            }
                        },
                        None => 1,
                    };

                    if w <= 0 || h <= 0 {
                        dropped.push((label, format!("size {w}x{h}")));
                        continue;
                    }
                    let tx = cx * CELL + x;
                    let ty = cy * CELL + y;
                    if tx < 0 || tx >= width * CELL || ty < 0 || ty >= height * CELL {
                        dropped.push((
                            label,
                            format!(
                                "at tile {tx},{ty}, outside the {}x{} map",
                                width * CELL,
                                height * CELL
                            ),
                        ));
                        continue;
                    }
                    if kind == "lot" {
                        let ref_s = map_attr.unwrap_or("");
                        let errs = checked.entry(ref_s.to_string()).or_insert_with(|| {
                            if !ref_s.is_empty() && base.join(ref_s).is_file() {
                                Vec::new()
                            } else {
                                vec!["the file is missing".into()]
                            }
                        });
                        if !errs.is_empty() {
                            let reason: Vec<&str> = errs.iter().take(2).map(String::as_str).collect();
                            dropped.push((label, reason.join("; ")));
                            continue;
                        }
                    }
                    let ncx = tx.div_euclid(CELL);
                    let ncy = ty.div_euclid(CELL);
                    if (ncx, ncy) != key {
                        moved += 1;
                        body = replace_attr_first(&body, "x", tx - ncx * CELL);
                        body = replace_attr_first(&body, "y", ty - ncy * CELL);
                    }
                    placed
                        .entry((ncx, ncy))
                        .or_default()
                        .push(Entry::Item { indent, kind, body });
                }
            }
        }
    }

    let all_on_map = order.iter().all(|&(cx, cy)| on_map(cx, cy));
    if moved == 0 && dropped.is_empty() && all_on_map {
        fs::write(out_path, "changed=0\nmoved=0\n").map_err(|e| e.to_string())?;
        return Ok(());
    }

    let mut out_lines: Vec<String> = head.iter().map(|s| (*s).to_string()).collect();
    let default_indent = order
        .first()
        .and_then(|k| cells.get(k))
        .map(|c| c.indent)
        .unwrap_or(" ");

    let mut keys_to_write: Vec<(i64, i64)> = placed
        .keys()
        .copied()
        .chain(order.iter().copied())
        .filter(|&(cx, cy)| on_map(cx, cy))
        .collect();
    keys_to_write.sort_unstable();
    keys_to_write.dedup();

    for key in keys_to_write {
        let (indent, rest) = match cells.get(&key) {
            Some(c) => (c.indent, c.rest.as_str()),
            None => (default_indent, " map=\"\""),
        };
        out_lines.push(format!("{indent}<cell x=\"{}\" y=\"{}\"{rest}>", key.0, key.1));
        if let Some(entries) = placed.get(&key) {
            for e in entries {
                match e {
                    Entry::Raw(line) => out_lines.push((*line).to_string()),
                    Entry::Item { indent, kind, body } => {
                        out_lines.push(format!("{indent}<{kind}{body}/>"));
                    }
                }
            }
        }
        out_lines.push(format!("{indent}</cell>"));
    }
    for s in tail {
        out_lines.push(s.to_string());
    }

    let bak_name = format!(
        "{}.bak",
        Path::new(pzw_path)
            .file_name()
            .and_then(|n| n.to_str())
            .ok_or("invalid pzw filename")?
    );
    let bak_path = base.join(bak_name);
    fs::copy(pzw_path, bak_path).map_err(|e| e.to_string())?;
    let mut final_text = out_lines.join(newline);
    final_text.push_str(newline);
    fs::write(pzw_path, final_text.as_bytes()).map_err(|e| e.to_string())?;

    let mut report = format!("changed=1\nmoved={moved}\n");
    for (what, why) in dropped {
        report.push_str(&format!(
            "{}\t{}\n",
            what.replace(['\t', '\n', '\r'], " "),
            why.replace(['\t', '\n', '\r'], " ")
        ));
    }
    fs::write(out_path, report).map_err(|e| e.to_string())
}
