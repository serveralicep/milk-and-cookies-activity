
import React, { useId } from "react";

export default function SatinBow({
    width = 90
}) {

    const gradient = useId();

    return (

        <svg
            viewBox="0 0 100 65"
            xmlns="http://www.w3.org/2000/svg"
            width={width}
            aria-hidden="true"
            style={{
                display: "block",
                margin: "0 auto",
                pointerEvents: "none"
            }}
        >

            <defs>

                <linearGradient
                    id={gradient}
                    x1="0%"
                    y1="0%"
                    x2="100%"
                    y2="100%"
                >

                    <stop
                        offset="0%"
                        stopColor="#FFFFFF"
                    />

                    <stop
                        offset="35%"
                        stopColor="#F7F5F0"
                    />

                    <stop
                        offset="70%"
                        stopColor="#E8E6E3"
                    />

                    <stop
                        offset="100%"
                        stopColor="#FFFEFC"
                    />

                </linearGradient>

            </defs>

            <g
                transform="translate(50 26)"
                fill={`url(#${gradient})`}
                stroke="var(--color-lace)"
                strokeWidth=".7"
            >

                <path
                    d="M-3 0 C-35 -25 -39 17 -3 5
                       L-16 27 L-6 23 L2 6
                       L13 27 L17 20 L4 3
                       C39 17 35 -25 4 0Z"
                />

                <path
                    d="M-4 2 Q-20 -9 -28 -4
                       M4 2 Q20 -9 28 -4"
                    fill="none"
                />

                <path
                    d="M-5 5 Q-13 13 -14 21
                       M5 5 Q12 12 15 19"
                    fill="none"
                    opacity=".6"
                />

                <ellipse
                    rx="4"
                    ry="5"
                    fill="var(--color-surface)"
                />

            </g>

        </svg>

    );

}
