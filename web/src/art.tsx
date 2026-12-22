// Custom worlds get a chart without assuming any physical geography.
function Compass() {
  return (
    <svg
      className="art"
      viewBox="0 0 1200 320"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      <defs>
        <radialGradient id="atlas-wash" cx=".61" cy=".42" r=".69">
          <stop stopColor="#43746f" />
          <stop offset="1" stopColor="#112f36" />
        </radialGradient>
        <pattern id="grid" width="44" height="44" patternUnits="userSpaceOnUse">
          <path d="M0 44V0h44" fill="none" stroke="#ffe8ad" opacity=".17" />
        </pattern>
        <g id="point">
          <path d="M0 -116L23 0H-23Z" fill="#cf764d" />
          <path d="M0 -116L23 0H0Z" fill="#ffe7a6" />
        </g>
      </defs>
      <path fill="url(#atlas-wash)" d="M0 0h1200v320H0z" />
      <path fill="url(#grid)" d="M0 0h1200v320H0z" />
      <g fill="none" stroke="#d6c287" strokeWidth="1.2">
        {Array.from({ length: 15 }, (_, i) => (
          <g key={i} opacity={i % 4 === 0 ? 0.6 : 0.29}>
            <path
              transform={"translate(" + -i * 14 + " " + -i * 8 + ")"}
              d="M-90 350C148 306 160 180 248 215S432 173 396 110S580 80 562 -90"
            />
            <path
              transform={"translate(" + i * 16 + " " + i * 7 + ")"}
              d="M820 360Q880 295 855 244T975 111T1144 -180"
            />
          </g>
        ))}
        <path
          strokeDasharray="5 10"
          strokeWidth="3"
          d="M38 98Q169 61 278 157T531 152Q600 81 696 150T946 161T1237 180"
        />
      </g>
      <g transform="translate(704,147) rotate(18)" fill="none" stroke="#f6da9c">
        {[60, 81, 88, 130, 224].map((r) => (
          <circle key={r} r={r} opacity={r > 130 ? 0.32 : 0.85} />
        ))}
        {Array.from({ length: 72 }, (_, i) => (
          <path
            key={i}
            transform={"rotate(" + i * 5 + ")"}
            d={i % 3 ? "M0 -87v5" : "M0 -87v13"}
          />
        ))}
        {[45, 135, 225, 315].map((n) => (
          <use
            key={n}
            href="#point"
            transform={"rotate(" + n + ") scale(.66)"}
          />
        ))}
        {[0, 90, 180, 270].map((n) => (
          <use key={n} href="#point" transform={"rotate(" + n + ")"} />
        ))}
        <circle r="18" fill="#193c44" />
        <circle r="7" fill="#f6da9c" />
      </g>
      <g fill="#ffdfa1">
        {[
          [202, 65],
          [531, 152],
          [946, 161],
          [1160, 54],
          [400, 264],
          [850, 68],
          [290, 140],
          [508, 37],
        ].map(([x, y]) => (
          <path
            key={x}
            transform={"translate(" + x + " " + y + ")"}
            d="M0-10L2-2 9 0 2 2 0 10-2 2-9 0-2-2Z"
          />
        ))}
      </g>
    </svg>
  );
}

export function Panorama({
  space = false,
  custom = false,
}: {
  space?: boolean;
  custom?: boolean;
}) {
  if (custom) return <Compass />;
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
