
import React, { useId } from "react";

export default function LaceTrim({
    inverted = false
}) {

    const id = useId();

    const mesh = `${id}-mesh`;
    const flower = `${id}-flower`;
    const lace = `${id}-lace`;

    return (

        <svg
            className="lace-trim"
            viewBox="0 0 600 48"
            xmlns="http://www.w3.org/2000/svg"
            aria-hidden="true"
            style={{
                display: "block",
                width: "100%",
                height: "auto",
                pointerEvents: "none",
                transform: inverted
                    ? "scaleY(-1)"
                    : undefined
            }}
        >

            <defs>

                <pattern
                    id={mesh}
                    width="5"
                    height="5"
                    patternUnits="userSpaceOnUse"
                >
                    <path
                        d="M0 0L5 5M5 0L0 5"
                        stroke="var(--color-lace)"
                        strokeWidth=".25"
                        opacity=".5"
                    />
                </pattern>

                <g
                    id={flower}
                    fill="none"
                    stroke="var(--color-lace)"
                    strokeWidth=".48"
                >

                    {Array.from(
                        { length: 8 },
                        (_, i) => (

                            <g
                                key={i}
                                transform={`rotate(${i * 45})`}
                            >
                                <ellipse
                                    cx="0"
                                    cy="-4.5"
                                    rx="2.1"
                                    ry="4.5"
                                    fill="var(--color-white)"
                                    fillOpacity=".7"
                                />

                                <path
                                    d="M0 -2 Q-1 -5 0 -8"
                                />
                            </g>

                        )
                    )}

                    <circle
                        r="2.3"
                        fill="var(--color-surface)"
                    />

                    <circle
                        r="1"
                        strokeWidth=".35"
                    />

                </g>

                <g
                    id={lace}
                    fill="none"
                    stroke="var(--color-lace)"
                    strokeWidth=".45"
                >

                    <path
                        d="M0 0H60V13 Q50 38 30 43 Q10 38 0 13Z"
                        fill={`url(#${mesh})`}
                    />

                    <path
                        d="M0 13 Q10 38 30 43 Q50 38 60 13"
                    />

                    <path
                        d="M2 12 Q12 35 30 40 Q48 35 58 12"
                    />

                    <path
                        d="M4 4 Q30 35 56 4"
                    />

                    <path
                        d="M10 4 Q5 25 30 35 Q55 25 50 4"
                    />

                    <use
                        href={`#${flower}`}
                        x="30"
                        y="23"
                    />

                    <use
                        href={`#${flower}`}
                        transform="translate(12 12) scale(.65)"
                    />

                    <use
                        href={`#${flower}`}
                        transform="translate(48 12) scale(.65)"
                    />

                    {Array.from(
                        { length: 13 },
                        (_, i) => {

                            const x = i * 5;

                            const y = 13 + 30 *
                                Math.sin(i * Math.PI / 12);

                            return (

                                <ellipse
                                    key={i}
                                    cx={x}
                                    cy={y}
                                    rx="2.2"
                                    ry="3.2"
                                    transform={`rotate(${(i - 6) * -10},${x},${y})`}
                                />

                            );

                        }
                    )}

                    <path
                        d="M0 2H60 M0 5H60"
                        strokeWidth=".7"
                    />

                </g>

            </defs>

            {Array.from(
                { length: 10 },
                (_, i) => (

                    <use
                        key={i}
                        href={`#${lace}`}
                        transform={`translate(${i * 60},2)`}
                    />

                )
            )}

        </svg>

    );

}
