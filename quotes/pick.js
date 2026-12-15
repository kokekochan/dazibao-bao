// Dazibao daily pick. The reference implementation: Rust (desktop) and Kotlin
// (Android) copy it and are tested against quotes/vectors.json.
//
//   day   = days since 1970-01-01 of the LOCAL calendar date
//   index = ((day * 2654435761) mod 2^32) mod count
//
// Knuth's multiplicative hash: consecutive days land far apart in the list,
// and every device shows the same quote on the same date.
// Plain ES5 with no module syntax, so QML (.pragma library) can use it too.

function dayNumber(date) {
  var d = date || new Date()
  return Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000)
}

function indexForDay(day, count) {
  // day * 2654435761 stays below 2^53 for any day before the year 9000,
  // so the product is exact and >>> 0 takes it mod 2^32.
  return ((day * 2654435761) >>> 0) % count
}

// Omarchy "pt-BR", POSIX "pt_BR.UTF-8", browser "pt-br" -> "pt"; unknown -> "en".
function languageFor(code, languages) {
  var base = String(code || "").toLowerCase().split(/[-_.@]/)[0]
  return languages.indexOf(base) >= 0 ? base : "en"
}

function textIn(quote, lang) {
  if (lang === "zh") return quote.zh
  return (quote.tr && quote.tr[lang]) || quote.tr.en
}
