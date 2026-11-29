
import React, { useState } from "react";

import Bingo from "./activities/bingo/Bingo.jsx";

import Leaderboard from
    "./activities/bingo/Leaderboard.jsx";


export default function App() {

    const [screen, setScreen] = useState("bingo");

    return (

        <main className="activity-app">

            {screen === "leaderboard" ? (

                <Leaderboard
                    onBack={() => setScreen("bingo")}
                />

            ) : (

                <Bingo
                    onLeaderboard={() =>
                        setScreen("leaderboard")
                    }
                />

            )}

        </main>

    );

}
