//! The shared quotes and the daily pick. Mirrors quotes/pick.js; the tests
//! below check it against quotes/vectors.json, like every other client.
use std::collections::BTreeMap;
use std::sync::OnceLock;

use chrono::NaiveDate;
use serde::{Deserialize, Serialize};

#[derive(Deserialize, Serialize, Clone, Debug)]
pub struct Source {
    pub zh: String,
    pub en: String,
    pub year: u32,
}

#[derive(Deserialize, Serialize, Clone, Debug)]
pub struct Quote {
    pub id: String,
    pub zh: String,
    pub pinyin: String,
    pub source: Source,
    pub tr: BTreeMap<String, String>,
}

#[derive(Deserialize)]
pub struct Data {
    pub languages: Vec<String>,
    pub quotes: Vec<Quote>,
}

#[derive(Deserialize, Clone)]
pub struct Ui {
    pub open: String,
    pub open_book: String,
    pub copy: String,
    pub autostart: String,
    pub quit: String,
}

pub fn data() -> &'static Data {
    static DATA: OnceLock<Data> = OnceLock::new();
    DATA.get_or_init(|| serde_json::from_str(include_str!("../../../quotes/quotes.json")).expect("quotes.json"))
}

pub fn ui(lang: &str) -> Ui {
    static UI: OnceLock<BTreeMap<String, Ui>> = OnceLock::new();
    let all = UI.get_or_init(|| serde_json::from_str(include_str!("../../../quotes/ui.json")).expect("ui.json"));
    all.get(lang).or_else(|| all.get("en")).cloned().expect("ui.json has en")
}

/// Days since 1970-01-01 of a local calendar date.
pub fn day_number(date: NaiveDate) -> i64 {
    (date - NaiveDate::from_ymd_opt(1970, 1, 1).expect("epoch")).num_days()
}

/// ((day * 2654435761) mod 2^32) mod count, as in pick.js.
pub fn index_for_day(day: i64, count: usize) -> usize {
    ((day.wrapping_mul(2_654_435_761) as u64 & 0xFFFF_FFFF) % count as u64) as usize
}

pub fn for_date(date: NaiveDate) -> &'static Quote {
    let quotes = &data().quotes;
    &quotes[index_for_day(day_number(date), quotes.len())]
}

/// Chinese locales use Chinese. Other locales use English.
pub fn language_for(code: &str) -> String {
    let base = code
        .to_lowercase()
        .split(|c| c == '-' || c == '_' || c == '.' || c == '@')
        .next()
        .unwrap_or("")
        .to_string();
    if data().languages.contains(&base) { base } else { "en".into() }
}

pub fn text_in<'a>(quote: &'a Quote, lang: &str) -> &'a str {
    if lang == "zh" {
        return &quote.zh;
    }
    quote.tr.get(lang).or_else(|| quote.tr.get("en")).map(String::as_str).unwrap_or(&quote.zh)
}

pub fn source_line(quote: &Quote, lang: &str) -> String {
    if lang == "zh" {
        format!("{} {}", quote.source.zh, quote.source.year)
    } else {
        format!("{} · {}, {}", quote.source.zh, quote.source.en, quote.source.year)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn matches_shared_vectors() {
        let v: serde_json::Value = serde_json::from_str(include_str!("../../../quotes/vectors.json")).unwrap();
        let count = v["count"].as_u64().unwrap() as usize;
        assert_eq!(count, data().quotes.len(), "vectors are for another quote count");
        for case in v["cases"].as_array().unwrap() {
            let label = case["date"].as_str().unwrap();
            let date = NaiveDate::parse_from_str(label, "%Y-%m-%d").unwrap();
            let day = case["day"].as_i64().unwrap();
            assert_eq!(day_number(date), day, "{label}");
            assert_eq!(index_for_day(day, count) as u64, case["index"].as_u64().unwrap(), "{label}");
        }
    }

    #[test]
    fn languages() {
        assert_eq!(data().languages, ["zh", "en"]);
        assert_eq!(language_for("pt_BR.UTF-8"), "en");
        assert_eq!(language_for("zh-CN"), "zh");
        assert_eq!(language_for("zh_Hant_TW"), "zh");
        assert_eq!(language_for("de"), "en");
        assert_eq!(language_for("xx"), "en");
    }

    #[test]
    fn every_quote_has_every_language() {
        for q in &data().quotes {
            for l in data().languages.iter().filter(|l| *l != "zh") {
                assert!(q.tr.contains_key(l), "{} lacks {}", q.id, l);
            }
        }
        for l in &data().languages {
            let _ = ui(l);
        }
    }
}
