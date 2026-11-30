
import React, {
    useState,
    useEffect,
    useRef
} from "react";

import LaceTrim from "../../components/LaceTrim.jsx";
import SatinBow from "../../components/SatinBow.jsx";

import { bingoAPI } from "../../api.js";

import "./Bingo.css";


// ============================================================
// BINGO LINES
// ============================================================

const BINGO_LINES = [

    [0, 1, 2, 3, 4],
    [5, 6, 7, 8, 9],
    [10, 11, 12, 13, 14],
    [15, 16, 17, 18, 19],
    [20, 21, 22, 23, 24],

    [0, 5, 10, 15, 20],
    [1, 6, 11, 16, 21],
    [2, 7, 12, 17, 22],
    [3, 8, 13, 18, 23],
    [4, 9, 14, 19, 24],

    [0, 6, 12, 18, 24],
    [4, 8, 12, 16, 20]

];


// ============================================================
// BINGO ACTIVITY
// ============================================================

export default function Bingo({ onLeaderboard, onStudio, canManage }) {

    const [card, setCard] = useState(null);

    const [loading, setLoading] = useState(true);

    const [busy, setBusy] = useState(false);

    const [error, setError] = useState("");

    const [loadFailed, setLoadFailed] = useState(false);
    
    const [showPublishConfirm, setShowPublishConfirm] = useState(false);

    const [showRegenerateConfirm, setShowRegenerateConfirm] = useState(false);
    
    const [publication, setPublication] = useState(null);

    const requestLock = useRef(false);
    
    const saveQueue = useRef([]);
    
    const queueRunning = useRef(false);

    const queueRecovering = useRef(false);
    
    const latestCard = useRef(null);
    
    const confirmedCard = useRef(null);
    
    const [savingSquares, setSavingSquares] = useState(false);
    
function synchronizeCard(savedCard) {

    confirmedCard.current = savedCard;

    latestCard.current = savedCard;

    setCard(savedCard);

}



// ============================================================
// LOAD EXISTING CARD
// ============================================================

    async function loadCard() {

        if (requestLock.current) return;

        requestLock.current = true;

        setLoading(true);
        setError("");
        setLoadFailed(false);
        setShowPublishConfirm(false);
        setShowRegenerateConfirm(false);
        setPublication(null);

        try {

            const result = await bingoAPI.getCard();

            synchronizeCard(result.card);

        } catch (error) {

            setError(error.message);
            setLoadFailed(true);

        } finally {

            setLoading(false);
            requestLock.current = false;

        }

    }

    useEffect(() => {

        loadCard();

    }, []);


// ============================================================
// GENERATE NEW CARD
// ============================================================

    async function generateCard() {

        if (requestLock.current) return;

        requestLock.current = true;

        setBusy(true);
        setError("");

        try {

            const result = await bingoAPI.generateCard();

            synchronizeCard(result.card);

        } catch (error) {

            setError(error.message);

        } finally {

            setBusy(false);
            requestLock.current = false;

        }

    }


 // ============================================================
 // REGENERATE EXISTING BINGO CARD
 // ============================================================

async function regenerateCard() {

    const currentCard = latestCard.current;

    if (
        !currentCard?.card_id ||
        requestLock.current ||
        queueRunning.current ||
        queueRecovering.current
    ) {

        return;

    }

    requestLock.current = true;

    setBusy(true);
    setError("");
    setShowRegenerateConfirm(false);

    try {

        const result = await bingoAPI.regenerateCard(
            currentCard.card_id
        );

        if (!result?.card?.card_id) {

            throw new Error(
                "The server did not return your new card."
            );

        }

        synchronizeCard(result.card);

        setShowPublishConfirm(false);
        setPublication(null);
        setLoadFailed(false);

    } catch (error) {

        setError(error.message);

        try {

            const result = await bingoAPI.getCard();

            synchronizeCard(result.card);

            setShowPublishConfirm(false);
            setPublication(null);

        } catch {

            setLoadFailed(true);

            setError(
                "Unable to verify your active Bingo card. " +
                "Please reload your card."
            );

        }

    } finally {

        setBusy(false);

        requestLock.current = false;

    }

}

// ============================================================
// SAVE SQUARE COMPLETION
// ============================================================

    
async function publishCard() {

    const currentCard = latestCard.current;

    if (
        !currentCard?.card_id ||
        !currentCard.can_publish ||
        requestLock.current ||
        queueRunning.current ||
        queueRecovering.current ||
        saveQueue.current.length > 0 ||
        loadFailed
    ) {
        return;
    }

    requestLock.current = true;

    setBusy(true);
    setError("");
    setPublication(null);
    setShowPublishConfirm(false);

    try {

        const result = await bingoAPI.publishCard(
            currentCard.card_id
        );

        if (
            !result?.published ||
            !result?.card?.card_id
        ) {

            throw new Error(
                "Unable to verify publication."
            );

        }

        synchronizeCard(result.card);

        setLoadFailed(false);

        if (
            result.card.card_id === currentCard.card_id
        ) {

            setPublication({
                messageUrl: result.message_url
            });

        } else {

            setError(
                "Your previous card was published. " +
                "Your active card has changed."
            );

        }

    } catch (error) {

        setError(error.message);

        try {

            const result = await bingoAPI.getCard();

            synchronizeCard(result.card);

            setLoadFailed(false);

        } catch {

            setLoadFailed(true);

            setError(
                "Unable to verify publication status. " +
                "Please reload your card."
            );

        }

    } finally {

        setBusy(false);

        requestLock.current = false;

    }

}
    

async function processSaveQueue() {

    if (queueRunning.current) return;

    queueRunning.current = true;
    requestLock.current = true;

    setSavingSquares(true);

    try {

        while (saveQueue.current.length > 0) {

            const change = saveQueue.current[0];

            const result = await bingoAPI.setSquare(
                change.index,
                change.completed,
                change.cardId
            );

            if (!result?.card) {

                throw new Error(
                    "The server did not return your saved card."
                );

            }

            if (result.card.card_id !== change.cardId) {

                throw new Error(
                    "Your active Bingo card has changed."
                );

            }

            confirmedCard.current = result.card;

            saveQueue.current.shift();

            const completed = new Set(
                result.card.completed
            );

            for (const pending of saveQueue.current) {

                if (
                    pending.cardId !== result.card.card_id
                ) {
                    continue;
                }

                if (pending.completed) {

                    completed.add(pending.index);

                } else {

                    completed.delete(pending.index);

                }

            }

            const updatedCard = {
                ...result.card,
                completed: [...completed]
            };

            latestCard.current = updatedCard;

            setCard(updatedCard);

        }

    } catch (error) {

        queueRecovering.current = true;

        setBusy(true);

        saveQueue.current = [];

        try {

            const result = await bingoAPI.getCard();

            synchronizeCard(result.card);

            setShowPublishConfirm(false);
            setPublication(null);

            setError(
                "Some changes could not be saved. " +
                "Your saved card has been restored."
            );

        } catch {

            synchronizeCard(confirmedCard.current);

            setLoadFailed(true);

            setError(
                "Unable to verify saved progress. " +
                "Please reload your card."
            );

        }

    } finally {

        queueRecovering.current = false;
        queueRunning.current = false;
        requestLock.current = false;

        setBusy(false);
        setSavingSquares(false);

    }

}


function toggleSquare(index) {

    const currentCard = latestCard.current;

    if (
        !currentCard ||
        !currentCard.card_id ||
        queueRecovering.current ||
        (requestLock.current && !queueRunning.current) ||
        currentCard.board[index] === null
    ) {

        return;

    }

    setError("");

    const completed = new Set(
        currentCard.completed
    );

    const shouldComplete = !completed.has(index);

    if (shouldComplete) {

        completed.add(index);

    } else {

        completed.delete(index);

    }

    const updatedCard = {
        ...currentCard,
        completed: [...completed]
    };

    latestCard.current = updatedCard;

    setCard(updatedCard);

    saveQueue.current.push({

        index,

        completed: shouldComplete,

        cardId: currentCard.card_id

    });

    processSaveQueue();

}

    
// ============================================================
// CARD STATISTICS
// ============================================================

    const board = card?.board ?? [];

    const completed = card?.completed ?? [];

    const completedLines = BINGO_LINES.filter(
        line => line.every(
            square => completed.includes(square)
        )
    );

    const winningSquares = new Set(
        completedLines.flat()
    );

    const progress = completed.length / 25 * 100;

    const blackout = completed.length === 25;


// ============================================================
// INTERFACE
// ============================================================

    return (

        <section className="bingo-card">

            <LaceTrim />

            <div className="bingo-content">

                <header className="bingo-header">

                    <SatinBow width={52} />

                    <p className="bingo-brand">
                        Milk &amp; Cookies
                    </p>

                    <h1 className="bingo-title">
                        RAID BINGO
                    </h1>

                    <p className="bingo-subtitle">
                        A little collection of challenges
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
                            Opening your Bingo card...
                        </p>

                    </div>

                ) : loadFailed ? (

                    <div className="bingo-empty">

                        <button
                            className="bingo-action"
                            onClick={loadCard}
                        >
                            Try Again
                        </button>

                    </div>

                ) : !card ? (

                    <div className="bingo-empty">

                        <span className="empty-heart">
                            ♡
                        </span>

                        <h2>
                            Your Personal Bingo Card
                        </h2>

                        <p>
                            A little collection of challenges,
                            made just for you.
                        </p>

                        <button
                            className="bingo-action"
                            onClick={generateCard}
                            disabled={busy}
                        >

                            {busy
                                ? "Creating your card..."
                                : "♡ Generate My Card"}

                        </button>

                    </div>

                ) : (

                    <>

                        <div className="bingo-board-layout">

                            <div className="bingo-board-panel">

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
                            aria-busy={busy}
                        >

                            {board.map((challenge, index) => {

                                const isFree =
                                    challenge === null;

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
                                        disabled={
                                            isFree ||
                                            busy ||
                                            showRegenerateConfirm ||
                                            showPublishConfirm
                                        }
                                        aria-pressed={isCompleted}
                                        onClick={() =>
                                            toggleSquare(index)
                                        }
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

                        </div>

                        <div className="bingo-control-panel">

                            <h2 className="bingo-panel-title">
                                Your Progress
                            </h2>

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

                        <div className="bingo-save-status">

                            {busy || savingSquares
                                ? "Saving your progress..."
                                : error
                                    ? "Please check your progress"
                                    : "♡ Progress saved"}

                        </div>

                        
<div className="bingo-actions">

    <button
        className="bingo-action"
        onClick={loadCard}
        disabled={busy || savingSquares}
    >
        Refresh Card
    </button>

    <button
        className="bingo-action"
        disabled={
            busy ||
            savingSquares ||
            showRegenerateConfirm
        }
        onClick={() => {

            setShowRegenerateConfirm(true);
            setShowPublishConfirm(false);

        }}
    >
        ♡ Generate New Card
    </button>

</div>

{showRegenerateConfirm && (

    <div className="bingo-publication">

        <span className="publication-heart">
            ♡
        </span>

        <h3>Generate a new card?</h3>

        <p>
            Your current card will be archived
            and replaced with a new collection
            of challenges.
        </p>

        <div className="bingo-stats">

            <div className="bingo-stat">

                <span className="stat-label">
                    Current progress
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

        <p>
            Your new card will start with
            fresh progress.
        </p>

        <div className="bingo-actions">

            <button
                className="bingo-action"
                disabled={busy || savingSquares}
                onClick={regenerateCard}
            >
                ♡ Generate New Card
            </button>

            <button
                className="bingo-action"
                disabled={busy}
                onClick={() =>
                    setShowRegenerateConfirm(false)
                }
            >
                Keep Current Card
            </button>

        </div>

    </div>

)}

<div className="bingo-actions">

    <button
        className="bingo-action"
        onClick={onLeaderboard}
        disabled={busy || loading || savingSquares}
    >
        ♡ Leaderboard
    </button>

</div>



                
{card?.can_publish &&
    !loading &&
    !loadFailed &&
    !showPublishConfirm &&
    !showRegenerateConfirm && (

    <div className="bingo-publication">

        <span className="publication-heart">
            ♡
        </span>

        <h3>
            {card.blackout
                ? "Congratulations on your Blackout!"
                : "You achieved Bingo!"}
        </h3>

        <p>
            Would you like to share your achievement
            with the community?
        </p>

        <button
            className="bingo-action publish-button"
            disabled={busy || loading || savingSquares}
            onClick={() => {
                setShowPublishConfirm(true);
                setPublication(null);
            }}
        >
            ♡ Publish My Card
        </button>

        <small>
            Your card remains private unless
            you choose to publish it.
        </small>

    </div>

)}

{card?.can_publish &&
    !loading &&
    !loadFailed &&
    showPublishConfirm &&
    !showRegenerateConfirm && (

    <div className="bingo-publication">

        <span className="publication-heart">
            ♡
        </span>

        <h3>Share your achievement?</h3>

        <p>
            An image of your current Bingo card
            will be posted in your server's
            designated publication channel.
        </p>

        <div className="bingo-actions">

            <button
                className="bingo-action publish-button"
                disabled={busy || savingSquares}
                onClick={publishCard}
            >
                Confirm Publication
            </button>

            <button
                className="bingo-action"
                disabled={busy}
                onClick={() =>
                    setShowPublishConfirm(false)
                }
            >
                Keep Private
            </button>

        </div>

    </div>

)}

{publication && (

    <div
        className="bingo-publication publication-success"
        role="status"
    >

        <span className="publication-heart">
            ♥
        </span>

        <h3>Your card has been published!</h3>

        <p>
            Your achievement has been shared
            with the community.
        </p>

        <button
            className="bingo-action"
            onClick={() => setPublication(null)}
        >
            Continue Playing
        </button>

    </div>

)}

                        </div>
                    </div>
                    </>
                )}

                {(!card || loadFailed) && !loading && (
                    <div className="bingo-actions">
                        <button className="bingo-action" onClick={onLeaderboard} disabled={busy || savingSquares}>
                            ♡ Leaderboard
                        </button>
                    </div>
                )}

                {canManage && <div className="bingo-actions"><button className="bingo-action" disabled={busy || loading || savingSquares || showPublishConfirm || showRegenerateConfirm} onClick={() => { if (!requestLock.current && !queueRunning.current) onStudio(); }}>♡ Open Studio</button></div>}
                <footer className="bingo-footer">

                    Good luck, little cookies.

                </footer>

            </div>

            <LaceTrim inverted />

        </section>

    );

}
