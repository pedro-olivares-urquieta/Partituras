\version "2.24.0"

\header {
  title = "Billie's Bounce"
  subtitle = "Partitura + tablatura de bajo"
  composer = "Charlie Parker"
  instrument = "Bass"
}

\paper {
  indent = 16\mm
  ragged-right = ##f
  tagline = "Fuente: partituras/billies-bounce_parker_curley-russell_JBT-000000535.pdf"
}

music = {
  \clef bass
  \key f \major
  \time 4/4
    r1_\markup \italic "intro" |
    a,4^\markup \bold "Am7" a,4 a,4 a,4 |
    des,4^\markup \bold "Db9#11" des,4 des,4 des,4 |
    g,4^\markup \bold "Gm7b5" g,4 g,4 g,4 |
    c4^\markup \bold "C7#9" c4 ges,4^\markup \bold "Gb7" ges,4 |
    f,4^\markup \bold "F7"_\markup \italic "chorus 1" a,4 c4 ees4 |
    bes,4^\markup \bold "Bb7" d4 f,4 aes,4 |
    f,4^\markup \bold "F7" a,4 c4 a,4 |
    f,4^\markup \bold "F7" c4 bes,4 a,4 |
    bes,4^\markup \bold "Bb7" d4 f4 aes,4 |
    b,4^\markup \bold "Bdim7" d4 f4 aes,4 |
    f,4^\markup \bold "F7" a,4 c4 e4 |
    d4^\markup \bold "D7" fis,4 a,4 c4 |
    g,4^\markup \bold "Gm7" bes,4 d4 f,4 |
    c4^\markup \bold "C7" e,4 bes,4 g,4 |
    f,4^\markup \bold "F7" a,4 d4^\markup \bold "D7" c4 |
    g,4^\markup \bold "Gm7" bes,4 c4^\markup \bold "C7" e,4 |
    f,4^\markup \bold "F7"_\markup \italic "chorus 2" g,4 a,4 c4 |
    bes,4^\markup \bold "Bb7" c4 d4 f,4 |
    f,4^\markup \bold "F7" a,4 c4 ees4 |
    f,4^\markup \bold "F7" c4 a,4 f,4 |
    bes,4^\markup \bold "Bb7" aes,4 g,4 ges,4 |
    b,4^\markup \bold "Bdim7" d4 f,4 aes,4 |
    f,4^\markup \bold "F7" a,4 bes,4 b,4 |
    c4^\markup \bold "D7" a,4 fis,4 d,4 |
    g,4^\markup \bold "Gm7" bes,4 d4 f4 |
    e,4^\markup \bold "C7" g,4 bes,4 c4 |
    f,4^\markup \bold "F7" a,4 d,4^\markup \bold "D7" fis,4 |
    g,4^\markup \bold "Gm7" bes,4 c4^\markup \bold "C7" e4 |
  \bar "|."
}

\score {
  \new StaffGroup <<
    \new Staff \with {
      instrumentName = "Bass"
    } {
      \override StringNumber.stencil = ##f
      \music
    }
    \new TabStaff \with {
      stringTunings = #bass-tuning
      instrumentName = "Tab"
    } {
      \clef moderntab
      \music
    }
  >>
  \layout { }
}
