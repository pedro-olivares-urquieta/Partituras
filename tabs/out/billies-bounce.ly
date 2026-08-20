\version "2.24.0"

\header {
  title = "Billie's Bounce"
  subtitle = "Partitura + tablatura de bajo"
  composer = "Charlie Parker"
  arranger = "Bass line: Curley Russell"
  meter = "Med. Swing"
  tagline = ##f
}

\paper {
  #(set-paper-size "a4")
  indent = 14\mm
  short-indent = 0\mm
  ragged-right = ##f
  ragged-last-bottom = ##t
  top-margin = 12\mm
  bottom-margin = 12\mm
  left-margin = 12\mm
  right-margin = 12\mm
  max-systems-per-page = 4
  system-system-spacing.basic-distance = #18
  system-system-spacing.minimum-distance = #14
  system-system-spacing.padding = #3
  score-system-spacing.basic-distance = #16
  markup-system-spacing.basic-distance = #10
  last-bottom-spacing.basic-distance = #12
  print-page-number = ##t
  oddFooterMarkup = \markup \fill-line {
    \fontsize #-1 \italic "partituras/billies-bounce_parker_curley-russell_JBT-000000535.pdf"
    \fontsize #-1 \fromproperty #'page:page-number-string
  }
  evenFooterMarkup = \oddFooterMarkup
}

harmony = \chordmode {
  \set majorSevenSymbol = \markup { maj7 }
    s1 |
    a1:m7 |
    des1:9.11+ |
    g1:m7.5- |
    c2:7.9+ ges2:7 |
    f1:7 |
    bes1:7 |
    f1:7 |
    f1:7 |
    bes1:7 |
    b1:dim7 |
    f1:7 |
    d1:7 |
    g1:m7 |
    c1:7 |
    f2:7 d2:7 |
    g2:m7 c2:7 |
    f1:7 |
    bes1:7 |
    f1:7 |
    f1:7 |
    bes1:7 |
    b1:dim7 |
    f1:7 |
    d1:7 |
    g1:m7 |
    c1:7 |
    f2:7 d2:7 |
    g2:m7 c2:7 |
}

music = {
  \tag #'notated { \clef bass }
  \tag #'notated { \key f \major }
  \tag #'tabbed { \clef moderntab }
  \time 4/4
  \tag #'notated { \tempo "Med. Swing" 4 = 168 }
    \mark \markup \box \italic "Intro"
    r1 |
    a,4\1 a,4\1 a,4\1 a,4\1 |
    des,4\3 des,4\3 des,4\3 des,4\3 |
    g,4\2 g,4\2 g,4\2 g,4\2 | \break
    c4\1 c4\1 ges,4\2 ges,4\2 | \bar "||"
    \break
    \mark \markup \box \italic "Chorus 1"
    f,4\2 a,4\1 c4\1 d4\1 |
    bes,4\1 d4\1 f,4\2 aes,4\1 |
    f,4\2 a,4\1 c4\1 a,4\1 |
    f,4\2 c4\1 bes,4\1 a,4\1 | \break
    bes,4\1 d4\1 f4\1 aes,4\2 |
    b,4\1 d4\1 f4\1 aes,4\2 |
    f,4\2 a,4\1 c4\1 e4\1 |
    d4\1 fis,4\2 a,4\1 c4\1 | \break
    g,4\2 bes,4\1 d4\1 f,4\2 |
    c4\1 e,4\2 g,4\1 bes,4\1 |
    f,4\2 a,4\1 d4\1 c4\1 |
    g,4\2 bes,4\1 c4\1 e,4\2 | \bar "||" \break
    \break
    \mark \markup \box \italic "Chorus 2"
    f,8\2 \xNote c8\1 a,4\1 c4\1 d4\1 |
    bes,4\1 c4\1 d4\1 f,4\2 |
    f,4\2 a,4\1 c8\1 d8\1 ees4\1 |
    d4\1 c4\1 bes,4\1 a,4\1 | \break
    bes,4\1 aes,4\1 g,4\1 ges,4\2 |
    f,4\2 aes,4\1 b,4\1 d4\1 |
    c4\1 a,4\1 f,4\2 e,4\2 |
    d,4\2 fis,4\2 a,4\1 c4\1 | \break
    g,8\2 a,8\2 bes,4\1 d4\1 f,4\2 |
    e,4\2 g,4\1 bes,4\1 c4\1 |
    f,4\2 a,4\1 d,4\2 fis,4\2 |
    g,4\2 bes,4\1 c8\1 \xNote bes,8\1 c4\1 |
  \bar "|."
}

\score {
  <<
    \new ChordNames \with {
      \override ChordName.font-size = #1.2
      \override ChordName.font-series = #'bold
    } { \harmony }
    \new StaffGroup \with {
      \consists "Span_bar_engraver"
    } <<
      \new Staff \with {
        instrumentName = "Bass"
        shortInstrumentName = ""
      } {
        \omit StringNumber
        \keepWithTag #'notated \music
      }
      \new TabStaff \with {
        stringTunings = #bass-tuning
        instrumentName = "Tab"
        shortInstrumentName = ""
        \omit TimeSignature
        \omit KeySignature
        \override TabNoteHead.font-size = #3
        \override Stem.stencil = ##f
        \override Beam.stencil = ##f
        \override Flag.stencil = ##f
      } {
        \keepWithTag #'tabbed \music
      }
    >>
  >>
  \layout {
    \context {
      \Score
      \override RehearsalMark.break-align-symbols = #'(time-signature)
      \override RehearsalMark.self-alignment-X = #LEFT
      \override RehearsalMark.font-size = #0.5
      \override SpacingSpanner.base-shortest-duration = #(ly:make-moment 1/8)
    }
    \context {
      \Staff
      \override VerticalAxisGroup.staff-staff-spacing.basic-distance = #12
    }
  }
}

\score {
  \unfoldRepeats \keepWithTag #'notated \music
  \midi { }
}
