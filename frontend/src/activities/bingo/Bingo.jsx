
import React, { useState } from "react";

import LaceTrim from "../../components/LaceTrim.jsx";
import SatinBow from "../../components/SatinBow.jsx";

import "./Bingo.css";

const SAMPLE_BOARD = [
    "Wipe timer killing us",
    "Wrong loadout equipped",
    "Killed by a teammate",
    "First try encounter",
    "Dying to a debuff timer",

    "Encounter Triumph Failed",
    "Accidental challenge completed",
    "Completed the raid",
    "Unholy greeting Moby",
    "AFK without saying anything",

    "Changing shaders",
    "Using the bathroom",
    null,
    "Challenge Failed",
    "Exotic engram drop",

    "Strafing during DPS",
    "Wipe",
    "Getting blown up by your weapon",
    "Red border completed",
    "Ordering food",

    "Flawless encounter",
    "ASMR",
    "Switching classes",
    "Getting a phone call",
    "Warlock jump"
];

const BINGO_LINES = [

    // Horizontal
    [0, 1, 2, 3, 4],
    [5, 6, 7, 8, 9],
    [10, 11, 12, 13, 14],
    [15, 16, 17, 18, 19],
    [20, 21, 22, 23, 24],

    // Vertical
    [0, 5, 10, 15, 20],
    [1, 6, 11, 16, 21],
    [2, 7, 12, 17, 22],
    [3, 8, 13, 18, 23],
    [4, 9, 14, 19, 24],

    // Diagonal
    [0, 6, 12, 18, 24],
    [4, 8, 12, 16, 20]

];

export default function Bingo() {

    const [board] = useState(SAMPLE_BOARD);

    const [completed, setCompleted] = useState([12]);

    const completedLines = BINGO_LINES.filter(
        line => line.every(
            square => completed.includes(square)
        )
    );

    const winningSquares = new Set(
        completedLines.flat()
    );

    const progress = (
        completed.length / board.length
    ) * 100;

    const blackout = completed.length === board.length;

    function toggleSquare(index) {

        if (board[index] === null) {
            return;
        }

        setCompleted(previous => {

            if (previous.includes(index)) {

                return previous.filter(
                    square => square !== index
                );

            }

            return [...previous, index];

        });

    }

    return (

        <section className="bingo-card">

            <LaceTrim />

            <div className="bingo-content">

                <header className="bingo-header">

                    <SatinBow width={85} />

                    <p className="bingo-brand">
                        Milk &amp; Cookies
                    </p>

                    <h1 className="bingo-title">
                        BINGO
                    </h1>

                    <p className="bingo-subtitle">
                        A little collection of challenges
                    </p>

                </header>

                <div className="bingo-letters">

                    {["B", "I", "N", "G", "O"].map(
                        letter => (

                            <span key={letter}>
                                {letter}
                            </span>

                        )
                    )}

                </div>

                <div
                    className="bingo-grid"
                    role="group"
                    aria-label="Bingo card"
                >

                    {board.map((challenge, index) => {

                        const isFree = challenge === null;

                        const isCompleted =
                            completed.includes(index);

                        const isWinning =
                            winningSquares.has(index);

                        const classes = [

                            "bingo-square",

                            isCompleted
                                ? "completed"
                                : "",

                            isFree
                                ? "free-square"
                                : "",

                            isWinning
                                ? "winning-square"
                                : ""

                        ].filter(Boolean).join(" ");

                        return (

                            <button
                                key={index}
                                type="button"
                                className={classes}
                                disabled={isFree}
                                aria-pressed={isCompleted}
                                onClick={() => toggleSquare(index)}
                            >

                                <span className="square-text">

                                    {isFree
                                        ? "FREE"
                                        : challenge}

                                </span>

                                {isCompleted && (

                                    <span
                                        className="square-heart"
                                        aria-hidden="true"
                                    >
                                        ♥
                                    </span>

                                )}

                            </button>

                        );

                    })}

                </div>

                <div className="bingo-stats">

                    <div className="bingo-stat">

                        <span className="stat-label">
                            Completed squares
                        </span>

                        <strong>
                            {completed.length}/25
                        </strong>

                    </div>

                    <div className="bingo-stat">

                        <span className="stat-label">
                            Bingo lines
                        </span>

                        <strong>
                            {completedLines.length}/12
                        </strong>

                    </div>

                </div>

                <div
                    className="bingo-progress"
                    role="progressbar"
                    aria-label="Card completion"
                    aria-valuemin={0}
                    aria-valuemax={25}
                    aria-valuenow={completed.length}
                >

                    <div
                        className="bingo-progress-fill"
                        style={{
                            width: `${progress}%`
                        }}
                    />

                </div>

                <div
                    className="bingo-celebration"
                    aria-live="polite"
                >

                    {blackout ? (

                        <span>
                            ♡ BLACKOUT! ♡
                        </span>

                    ) : completedLines.length > 0 ? (

                        <span>
                            ♡ BINGO! ♡
                        </span>

                    ) : null}

                </div>

                <footer className="bingo-footer">

                    Good luck, little cookies.

                </footer>

            </div>

            <LaceTrim inverted />

        </section>

    );

}
