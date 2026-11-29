
import { connectDiscord } from "./discord.js";


// ============================================================
// AUTHENTICATED API REQUEST
// ============================================================

export async function apiRequest(
    path,
    {
        method = "GET",
        body = undefined
    } = {}
) {

    const session = await connectDiscord();

    if (!session.guildId) {

        throw new Error(
            "Please open this Activity inside a Discord server."
        );

    }

    if (!session.accessToken) {

        throw new Error(
            "Discord authorization is missing."
        );

    }

    if (!path.startsWith("/api/")) {

        throw new Error(
            "Invalid API request path."
        );

    }

    const response = await fetch(path, {

        method,

        headers: {

            "Content-Type": "application/json",

            "Authorization":
                `Bearer ${session.accessToken}`,

            "X-Guild-ID":
                session.guildId

        },

        body: body === undefined
            ? undefined
            : JSON.stringify(body),

        cache: "no-store",

        redirect: "error"

    });

    const data = await response.json().catch(
        () => null
    );

    if (!response.ok) {

        throw new Error(

            typeof data?.detail === "string"

                ? data.detail

                : `Request failed (${response.status}).`

        );

    }

    return data;

}


// ============================================================
// BINGO API
// ============================================================

export const bingoAPI = {

    getCard() {

        return apiRequest(
            "/api/bingo/card"
        );

    },

    generateCard() {

        return apiRequest(
            "/api/bingo/card",
            {
                method: "POST"
            }
        );

    },

    setSquare(index, completed) {

        return apiRequest(
            "/api/bingo/square",
            {
                method: "POST",

                body: {
                    index,
                    completed
                }
            }
        );

    },

    getLeaderboard() {

        return apiRequest(
            "/api/bingo/leaderboard"
        );

    },

    publishCard() {

        return apiRequest(
            "/api/bingo/publish",
            {
                method: "POST"
            }
        );

    }

};
