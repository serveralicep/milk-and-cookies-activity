
import React, {
    useState,
    useEffect
} from "react";

import { bingoAPI } from "../../api.js";

import LaceTrim from "../../components/LaceTrim.jsx";
import SatinBow from "../../components/SatinBow.jsx";

import "./Bingo.css";
import "./Leaderboard.css";


const PAGE_SIZE = 5;


export default function Leaderboard({ onBack }) {

    const [entries, setEntries] = useState([]);

    const [page, setPage] = useState(0);

    const [loading, setLoading] = useState(true);

    const [error, setError] = useState("");


// ============================================================
// LOAD LEADERBOARD
// ============================================================

    async function loadLeaderboard() {

        setLoading(true);
        setError("");

        try {

            const result = await bingoAPI.getLeaderboard();

            setEntries(result.leaderboard ?? []);

            setPage(0);

        } catch (error) {

            setError(error.message);

        } finally {

            setLoading(false);

        }

    }

    useEffect(() => {

        loadLeaderboard();

    }, []);


// ============================================================
// PAGINATION
// ============================================================

    const totalPages = Math.max(
        1,
        Math.ceil(entries.length / PAGE_SIZE)
    );

    const visibleEntries = entries.slice(

        page * PAGE_SIZE,

        (page + 1) * PAGE_SIZE

    );


// ============================================================
// INTERFACE
// ============================================================

    return (

        <section className="bingo-card">

            <LaceTrim />

            <div className="bingo-content">

                <header className="bingo-header">

                    <SatinBow width={85} />

                    <p className="bingo-brand">
                        Milk &amp; Cookies
                    </p>

                    <h1 className="leaderboard-title">
                        Leaderboard
                    </h1>

                    <p className="bingo-subtitle">
                        A little friendly competition
                    </p>

                </header>

                {error && (

                    <div
                        className="bingo-error"
                        role="alert"
                    >
                        {error}
                    </div>

                )}

                {loading ? (

                    <div className="bingo-empty">

                        <span className="loading-heart">
                            ♡
                        </span>

                        <p>
                            Opening the leaderboard...
                        </p>

                    </div>

                ) : error ? (

                    <div className="bingo-empty">

                        <button
                            className="bingo-action"
                            onClick={loadLeaderboard}
                        >
                            Try Again
                        </button>

                    </div>

                ) : entries.length === 0 ? (

                    <div className="bingo-empty">

                        <span className="empty-heart">
                            ♡
                        </span>

                        <p>
                            No Bingo cards have been
                            created yet.
                        </p>

                    </div>

                ) : (

                    <>

                        <div className="leaderboard-labels">

                            <span>Rank</span>
                            <span>Player</span>
                            <span>Squares</span>
                            <span>Lines</span>

                        </div>

                        <div className="leaderboard-list">

                            {visibleEntries.map(entry => (

                                <div
                                    key={entry.user_id}
                                    className={
                                        "leaderboard-row" +
                                        (entry.is_you
                                            ? " current-player"
                                            : "")
                                    }
                                >

                                    <span className="player-rank">

                                        {entry.rank}

                                    </span>

                                    <div className="player-info">

                                        
<div className="player-avatar">

    <span aria-hidden="true">
        ♡
    </span>

    {entry.avatar_url && (

        <img
            src={entry.avatar_url}
            alt=""
            loading="lazy"
            referrerPolicy="no-referrer"
            onError={(event) => {

                event.currentTarget.style.display =
                    "none";

            }}
        />

    )}

</div>

                                        <div className="player-details">

                                            <span className="player-name">

                                                {entry.display_name ||
                                                    (entry.is_you
                                                        ? "You"
                                                        : `Player #${entry.rank}`)}

                                                {entry.is_you &&
                                                    entry.display_name
                                                    ? " (You)"
                                                    : ""}

                                            </span>

                                            {entry.blackout && (

                                                <span className="player-blackout">

                                                    ♡ Blackout

                                                </span>

                                            )}

                                        </div>

                                    </div>

                                    <span className="player-score">

                                        {entry.completed}/25

                                    </span>

                                    <span className="player-score">

                                        {entry.lines}

                                    </span>

                                </div>

                            ))}

                        </div>

                        <div className="leaderboard-pagination">

                            <button
                                className="bingo-action"
                                disabled={page === 0}
                                onClick={() =>
                                    setPage(previous => previous - 1)
                                }
                            >
                                ‹
                            </button>

                            <span>

                                Page {page + 1} of {totalPages}

                            </span>

                            <button
                                className="bingo-action"
                                disabled={page >= totalPages - 1}
                                onClick={() =>
                                    setPage(previous => previous + 1)
                                }
                            >
                                ›
                            </button>

                        </div>

                    </>

                )}

                <div className="bingo-actions">

                    <button
                        className="bingo-action"
                        onClick={onBack}
                    >
                        ♡ My Card
                    </button>

                    <button
                        className="bingo-action"
                        onClick={loadLeaderboard}
                        disabled={loading}
                    >
                        Refresh
                    </button>

                </div>

                <footer className="bingo-footer">

                    Every little victory counts.

                </footer>

            </div>

            <LaceTrim inverted />

        </section>

    );

}
