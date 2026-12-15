//! Theme colours for the card. On Omarchy it is the current theme's palette
//! (so `lucia-accent` and theme switches carry over); on Windows the system
//! accent; elsewhere None, and the card follows the OS light/dark mode.
use serde::Serialize;

#[derive(Serialize, Clone)]
pub struct Theme {
    pub accent: String,
    pub background: Option<String>,
    pub foreground: Option<String>,
    pub source: &'static str,
}

pub fn current() -> Option<Theme> {
    omarchy().or_else(system)
}

fn omarchy() -> Option<Theme> {
    let home = std::env::var_os("HOME")?;
    let path = std::path::Path::new(&home).join(".local/state/omarchy/current/theme/colors.toml");
    let text = std::fs::read_to_string(path).ok()?;
    let get = |key: &str| {
        text.lines().find_map(|line| {
            let (k, v) = line.split_once('=')?;
            let v = v.trim().trim_matches('"');
            (k.trim() == key && v.len() == 7 && v.starts_with('#') && v[1..].chars().all(|c| c.is_ascii_hexdigit()))
                .then(|| v.to_string())
        })
    };
    Some(Theme { accent: get("accent")?, background: get("background"), foreground: get("foreground"), source: "omarchy" })
}

#[cfg(windows)]
fn system() -> Option<Theme> {
    use winreg::enums::HKEY_CURRENT_USER;
    use winreg::RegKey;
    let key = RegKey::predef(HKEY_CURRENT_USER).open_subkey("Software\\Microsoft\\Windows\\DWM").ok()?;
    let abgr: u32 = key.get_value("AccentColor").ok()?;
    let (r, g, b) = (abgr & 0xff, (abgr >> 8) & 0xff, (abgr >> 16) & 0xff);
    Some(Theme { accent: format!("#{r:02x}{g:02x}{b:02x}"), background: None, foreground: None, source: "windows" })
}

#[cfg(not(windows))]
fn system() -> Option<Theme> {
    None
}
