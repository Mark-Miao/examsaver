interface Props {
  className?: string
}

export function LogoMark({ className = '' }: Props) {
  return (
    <svg
      className={className}
      viewBox="56 18 144 194"
      fill="none"
      role="img"
      aria-label="Examsaver"
    >
      <g stroke="currentColor" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M70 198V64L79 30L103 52H153L177 30L186 64V198L128 171L70 198Z" />
        <circle cx="105" cy="103" r="14" />
        <circle cx="151" cy="103" r="14" />
        <path d="M121 129Q128 137 135 129" strokeWidth="7" />
      </g>
      <g fill="currentColor">
        <circle cx="105" cy="103" r="3.5" />
        <circle cx="151" cy="103" r="3.5" />
      </g>
      <g
        stroke="currentColor"
        strokeWidth="5"
        strokeLinecap="round"
        opacity="0.42"
      >
        <path d="M84 128q5 4 10 0" />
        <path d="M162 128q5 4 10 0" />
      </g>
    </svg>
  )
}
