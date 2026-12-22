// Original cut-paper harbour and orbital landscape, drawn entirely from local shapes.
export function Panorama({ space = false }: { space?: boolean }) {
  return (
    <svg
      className="art"
      viewBox="0 0 1200 320"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="sky" x2="0" y2="1">
          <stop stopColor={space ? "#0a182c" : "#8baea8"} />
          <stop offset="1" stopColor={space ? "#445d7e" : "#ffe5b2"} />
        </linearGradient>
        <linearGradient id="sea" x2="0" y2="1">
          <stop stopColor="#649393" />
          <stop offset="1" stopColor="#193c44" />
        </linearGradient>
        <pattern
          id="window"
          width="18"
          height="20"
          patternUnits="userSpaceOnUse"
        >
          <path fill="#d5af71" d="M6 10v-4q2-5 4 0v4z" />
        </pattern>
        <g id="boat">
          <path d="M-39 0h80l-14 9h-51zM0 1v-81h2V1z" fill="#122e35" />
          <path fill="#fcdfad" d="M-3-76L-31-8h28q-9-29 0-68" />
          <path fill="#b25233" d="M5-64Q32-42 35-6H6z" />
        </g>
      </defs>
      <path fill="url(#sky)" d="M0 0h1200v320H0z" />
      {space ? (
        <>
          {Array.from({ length: 120 }, (_, i) => (
            <circle
              key={i}
              cx={(i * 719) % 1200}
              cy={(i * 223) % 320}
              r={(i % 3) / 2 + 0.35}
              fill="#faecbf"
            />
          ))}
          <circle cx="920" cy="400" r="327" fill="#9ecdd5" />
          <circle cx="920" cy="416" r="338" fill="#437998" />
          <g
            transform="translate(470 160) rotate(-20)"
            stroke="#0c202a"
            fill="none"
          >
            <ellipse rx="232" ry="86" strokeWidth="22" />
            <path
              strokeWidth="20"
              d="M-280 0h560M0-148v315M-164-64l330 128M-164 64l330-128"
            />
            <path
              stroke="#eed59a"
              strokeDasharray="8 16"
              strokeWidth="5"
              d="M-262 0h530"
            />
          </g>
        </>
      ) : (
        <>
          <circle cx="728" cy="124" r="71" fill="#ffdf9e" />
          <path
            fill="#7a9691"
            d="M0 135L260 84 364 130 520 159 618 189 727 176 900 136 1000 159 1200 78V225H0Z"
          />
          <path
            fill="#52777a"
            d="M0 83L255 106 355 177 538 209 780 201 950 161 1200 139V235H0Z"
          />
          <path d="M0 211h1200v109H0z" fill="url(#sea)" />
          {Array.from({ length: 90 }, (_, i) => (
            <path
              key={i}
              stroke={i % 3 === 0 ? "#f9dfac" : "#82b2ae"}
              opacity=".55"
              d={
                "M" +
                ((i * 147) % 1190) +
                " " +
                (212 + ((i * 59) % 108)) +
                "h" +
                (12 + ((i * 29) % 75))
              }
            />
          ))}
          <path
            fill="#244851"
            d="M0 38L87 89 120 111 150 128 205 142 258 189 364 213 403 247 0 268ZM1200 113L1111 166 998 210 929 234H1200Z"
          />
          {Array.from({ length: 19 }, (_, i) => {
            const x = i * 21 - 9,
              y = 78 + i * 7 + ((i * 11) % 39);
            return (
              <g key={i} transform={"translate(" + x + " " + y + ")"}>
                <path fill={i % 2 ? "#426060" : "#345258"} d="M0 0h39v65H0z" />
                <path fill="url(#window)" d="M0 3h36v40H0z" />
                <path fill="#ac6046" d="M-3 0l23-12L42 0z" />
              </g>
            );
          })}
          <path
            fill="#18363a"
            d="M0 187L190 210 392 245 435 269 0 318zM1200 128L1131 160 1093 202 977 240 905 274 1200 288Z"
          />
          <g transform="translate(1008,210)">
            <path d="M-28 4l12-111h32L29 4Z" fill="#f1cf9b" />
            <path d="M-28 4l12-111H0V4Z" fill="#926352" />
            <path
              d="M-21-105h42v-9h-42zM-18-140h36l-18-17zM-15-140h30v26h-30z"
              fill="#24434a"
            />
            <path fill="#ffdb87" d="M-9-134H9v17H-9z" />
          </g>
          <use href="#boat" transform="translate(633 276) scale(1.3)" />
          <use href="#boat" transform="translate(812 238) scale(.55)" />
          <use href="#boat" transform="translate(493 232) scale(.38)" />
          <path
            fill="none"
            stroke="#254952"
            strokeWidth="2"
            d="M497 75q11-5 16 4q6-11 17-10M552 48q7-3 11 4q5-9 13-8M474 98q7-4 15 3q6-9 13-6"
          />
        </>
      )}
    </svg>
  );
}
