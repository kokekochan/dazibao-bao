// Dazibao for Windows, macOS and Linux: one quotation a day in the tray.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod quotes;
mod theme;

use std::sync::OnceLock;
use std::sync::Mutex;
use std::time::Duration;

use chrono::{Days, Local, NaiveDate};
use serde::Serialize;
use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::path::BaseDirectory;
use tauri::{AppHandle, Emitter, Manager, WindowEvent, Wry};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt};
use tauri_plugin_clipboard_manager::ClipboardExt;

/// The tray's first menu row shows today's quote; kept to update it at midnight.
struct Header(MenuItem<Wry>);

/// Set when a navigation request arrives before the webview has installed its
/// listener. The frontend drains this once it is ready, so the request cannot
/// be lost during cold start or a second-instance handoff.
#[derive(Default)]
struct Navigation(Mutex<Option<&'static str>>);

fn today() -> NaiveDate {
    Local::now().date_naive()
}

fn system_language() -> String {
    quotes::language_for(&sys_locale::get_locale().unwrap_or_else(|| "en".into()))
}

fn shorten(text: &str, max: usize) -> String {
    let mut out: String = text.chars().take(max).collect();
    if text.chars().count() > max {
        out.push('…');
    }
    out
}

fn tooltip(lang: &str) -> String {
    let q = quotes::for_date(today());
    if lang == "zh" {
        format!("{}\n{}", q.zh, q.pinyin)
    } else {
        format!("{}\n{}", q.zh, quotes::text_in(q, lang))
    }
}

#[derive(Serialize)]
struct Shown {
    #[serde(rename = "hasBook")]
    has_book: bool,
    #[serde(rename = "linuxWebKit")]
    linux_webkit: bool,
    quote: quotes::Quote,
    lang: String,
    date: String,
    offset: i64,
    languages: Vec<String>,
}

#[tauri::command]
fn quote(offset: i64, lang: Option<String>) -> Shown {
    let offset = offset.clamp(-3650, 0);
    let date = today().checked_sub_days(Days::new(offset.unsigned_abs())).unwrap_or_else(today);
    let data = quotes::data();
    let lang = lang.filter(|l| data.languages.contains(l)).unwrap_or_else(system_language);
    Shown {
        has_book: !cfg!(feature = "store"),
        linux_webkit: cfg!(target_os = "linux") && !cfg!(feature = "store"),
        quote: quotes::for_date(date).clone(),
        lang,
        date: date.format("%Y-%m-%d").to_string(),
        offset,
        languages: data.languages.clone(),
    }
}

#[tauri::command]
fn theme() -> Option<theme::Theme> {
    theme::current()
}

#[tauri::command]
fn copy(app: AppHandle, text: String) -> Result<(), String> {
    // Both translations and citations belong on the clipboard, even for c29q01.
    app.clipboard().write_text(text).map_err(|e| e.to_string())
}

/// The English search view uses the same 427 IDs as the bundled course.
#[tauri::command]
fn book(app: AppHandle) -> Option<serde_json::Value> {
    if cfg!(feature = "store") { return None; }
    static BOOK: OnceLock<Option<serde_json::Value>> = OnceLock::new();
    if let Some(book) = BOOK.get() {
        return book.clone();
    }
    let mut paths = Vec::new();
    if let Ok(path) = app.path().resolve("book/book.json", BaseDirectory::Resource) {
        paths.push(path);
    }
    // Preview/CI builds can read the complete book installed by
    // lucia-dazibao-install, so a slow content job never blocks the app.
    if let Ok(home) = app.path().home_dir() {
        paths.push(home.join(".local/share/dazibao/book/book.json"));
    }
    let found = paths.iter().find_map(|path| {
        std::fs::read_to_string(path).ok()
            .and_then(|text| serde_json::from_str::<serde_json::Value>(&text).ok())
            .filter(|value| value.get("chapters").is_some())
    });
    if found.is_some() {
        let _ = BOOK.set(found.clone());
    }
    found
}

/// One recitation, as raw bytes for the card's <audio>. `ext` is "opus" or "m4a"
/// (the card asks for what its webview can play); ids are checked so nothing
/// outside the bundled audio folder can be read.
#[tauri::command]
fn audio(app: AppHandle, id: String, ext: String) -> Result<tauri::ipc::Response, String> {
    let id_ok = (2..=8).contains(&id.len()) && id.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit());
    if !id_ok || !(ext == "opus" || ext == "m4a") {
        return Err("bad request".into());
    }
    let path = app.path().resolve(format!("audio/{id}.{ext}"), BaseDirectory::Resource).map_err(|e| e.to_string())?;
    if let Ok(bytes) = std::fs::read(&path) {
        return Ok(tauri::ipc::Response::new(bytes));
    }
    // The old shared edition has 425 IDs. Its English clips could read the
    // wrong passage. Only allow the shared fallback for daily recordings.
    if cfg!(feature = "store") || id.starts_with('c') { return Err("no recording".into()); }
    if let Ok(home) = app.path().home_dir() {
        let shared = home.join(".local/share/dazibao/audio").join(format!("{id}.{ext}"));
        if let Ok(bytes) = std::fs::read(shared) {
            return Ok(tauri::ipc::Response::new(bytes));
        }
    }
    Err("no recording".into())
}

fn navigate(app: &AppHandle, target: &'static str) {
    *app.state::<Navigation>().0.lock().unwrap() = Some(target);
    show_card(app);
    let _ = app.emit("navigate", ());
}

#[tauri::command]
fn take_request(state: tauri::State<'_, Navigation>) -> Option<&'static str> {
    state.0.lock().unwrap().take()
}

fn show_card(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn copy_today(app: &AppHandle) {
    let lang = system_language();
    let q = quotes::for_date(today());
    let second_line = if lang == "zh" { &q.pinyin } else { quotes::text_in(q, &lang) };
    let text = format!("{}\n{}\n— {}", q.zh, second_line, quotes::source_line(q, &lang));
    let _ = app.clipboard().write_text(text);
}

/// The day turned over: new tooltip, new header row, and tell the card.
fn refresh(app: &AppHandle) {
    let lang = system_language();
    if let Some(tray) = app.tray_by_id("main") {
        let _ = tray.set_tooltip(Some(tooltip(&lang)));
    }
    if let Some(header) = app.try_state::<Header>() {
        let _ = header.0.set_text(shorten(quotes::text_in(quotes::for_date(today()), &lang), 60));
    }
    let _ = app.emit("day-changed", ());
}

fn launch_target(args: &[String]) -> Option<&'static str> {
    if !cfg!(feature = "store") && args.iter().any(|a| a == "--book") {
        Some("book")
    } else if args.iter().any(|a| a == "--lesson")
        || (cfg!(feature = "store") && !args.iter().any(|a| a == "--autostart")) {
        Some("lesson")
    } else {
        None
    }
}

fn main() {
    let target = launch_target(&std::env::args().collect::<Vec<_>>());
    tauri::Builder::default()
        .manage(Navigation::default())
        // Must come first: a second launch (start menu, bar card, autostart twice)
        // reaches the tray app already running instead of making another tray icon.
        .plugin(tauri_plugin_single_instance::init(|app, args, _cwd| {
            if !args.iter().any(|a| a == "--autostart") {
                navigate(app, launch_target(&args).unwrap_or("lesson"));
            }
        }))
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec!["--autostart"])))
        .plugin(tauri_plugin_clipboard_manager::init())
        .invoke_handler(tauri::generate_handler![quote, theme, copy, book, audio, take_request])
        .setup(move |app| {
            // A tray app: no Dock icon on macOS.
            #[cfg(target_os = "macos")]
            app.set_activation_policy(tauri::ActivationPolicy::Accessory);

            let lang = system_language();
            let ui = quotes::ui(&lang);
            let first = shorten(quotes::text_in(quotes::for_date(today()), &lang), 60);
            let header = MenuItem::with_id(app, "header", first, true, None::<&str>)?;
            let open = MenuItem::with_id(app, "open", &ui.open, true, None::<&str>)?;
            let book_item = MenuItem::with_id(app, "book", &ui.open_book, true, None::<&str>)?;
            let copy_item = MenuItem::with_id(app, "copy", &ui.copy, true, None::<&str>)?;
            // The sandboxed Mac app cannot manage LaunchAgents in the user's Library.
            let login_item = !cfg!(all(feature = "store", target_os = "macos"));
            let enabled = login_item && app.autolaunch().is_enabled().unwrap_or(false);
            let autostart = CheckMenuItem::with_id(app, "autostart", &ui.autostart, true, enabled, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", &ui.quit, true, None::<&str>)?;
            let line_a = PredefinedMenuItem::separator(app)?;
            let line_b = PredefinedMenuItem::separator(app)?;
            let menu = if !login_item {
                Menu::with_items(app, &[&header, &line_a, &open, &copy_item, &line_b, &quit])?
            } else if cfg!(feature = "store") {
                Menu::with_items(app, &[&header, &line_a, &open, &copy_item, &autostart, &line_b, &quit])?
            } else {
                Menu::with_items(app, &[&header, &line_a, &open, &book_item, &copy_item, &autostart, &line_b, &quit])?
            };
            app.manage(Header(header.clone()));

            let autostart_item = autostart.clone();
            TrayIconBuilder::with_id("main")
                .icon(app.default_window_icon().expect("bundle icon").clone())
                .tooltip(tooltip(&lang))
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "header" | "open" => navigate(app, "lesson"),
                    "book" if !cfg!(feature = "store") => navigate(app, "book"),
                    "copy" => copy_today(app),
                    "autostart" if login_item => {
                        let launcher = app.autolaunch();
                        let on = launcher.is_enabled().unwrap_or(false);
                        let _ = if on { launcher.disable() } else { launcher.enable() };
                        let _ = autostart_item.set_checked(launcher.is_enabled().unwrap_or(!on));
                    }
                    "quit" => app.exit(0),
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event {
                        navigate(tray.app_handle(), "lesson");
                    }
                })
                .build(app)?;

            // Watch for the date to change (sleep, time zones and DST included).
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                let mut last = today();
                loop {
                    std::thread::sleep(Duration::from_secs(30));
                    let now = today();
                    if now != last {
                        last = now;
                        let h = handle.clone();
                        let _ = handle.run_on_main_thread(move || refresh(&h));
                    }
                }
            });
            if let Some(target) = target {
                navigate(app.handle(), target);
            }
            Ok(())
        })
        .on_window_event(|window, event| match event {
            // Closing the card only hides it; the tray icon stays.
            WindowEvent::CloseRequested { api, .. } => {
                api.prevent_close();
                let _ = window.hide();
            }
            // Like a tray popup: clicking elsewhere puts it away. Not on Linux,
            // where some compositors report focus late and it would never show.
            #[cfg(not(target_os = "linux"))]
            WindowEvent::Focused(false) => {
                let _ = window.hide();
            }
            _ => {}
        })
        .run(tauri::generate_context!())
        .expect("error while running Dazibao");
}

#[cfg(test)]
mod tests {
    #[test]
    fn store_opens_lesson_and_never_opens_private_book() {
        use super::launch_target;
        assert_eq!(launch_target(&["--autostart".into()]), None);
        assert_eq!(launch_target(&["--lesson".into()]), Some("lesson"));
        if cfg!(feature = "store") {
            assert_eq!(launch_target(&[]), Some("lesson"));
            assert_eq!(launch_target(&["--book".into()]), Some("lesson"));
            assert!(!super::quote(0, None).has_book);
            assert!(!super::quote(0, None).linux_webkit);
        } else {
            assert_eq!(launch_target(&[]), None);
            assert_eq!(launch_target(&["--book".into()]), Some("book"));
            assert!(super::quote(0, None).has_book);
            assert_eq!(super::quote(0, None).linux_webkit, cfg!(target_os = "linux"));
        }
    }

    #[test]
    fn latest_request_is_delivered_once() {
        let request = super::Navigation::default();
        for target in ["book", "lesson"] {
            *request.0.lock().unwrap() = Some(target);
        }
        assert_eq!(request.0.lock().unwrap().take(), Some("lesson"));
        assert_eq!(request.0.lock().unwrap().take(), None);
    }
}
