
import { DiscordSDK } from "@discord/embedded-app-sdk";

let connectionPromise = null;


// ============================================================
// INITIALIZE DISCORD
// ============================================================

async function initializeDiscord() {

    const clientId = import.meta.env.VITE_DISCORD_CLIENT_ID;

    if (!clientId) {

        throw new Error(
            "Discord client ID is not configured."
        );

    }

    const discordSdk = new DiscordSDK(clientId);

    await discordSdk.ready();


// ============================================================
// AUTHORIZE MEMBER
// ============================================================

    const { code } = await discordSdk.commands.authorize({

        client_id: clientId,

        response_type: "code",

        state: "",

        prompt: "none",

        scope: [
            "identify",
            "guilds.members.read"
        ]

    });


// ============================================================
// EXCHANGE AUTHORIZATION CODE
// ============================================================

    const response = await fetch("/api/auth/token", {

        method: "POST",

        headers: {
            "Content-Type": "application/json"
        },

        body: JSON.stringify({
            code
        })

    });

    if (!response.ok) {

        throw new Error(
            "Discord authorization failed."
        );

    }

    const { access_token } = await response.json();


// ============================================================
// AUTHENTICATE MEMBER
// ============================================================

    const auth = await discordSdk.commands.authenticate({

        access_token

    });

    if (!auth || !auth.user) {

        throw new Error(
            "Unable to authenticate Discord member."
        );

    }


// ============================================================
// RETURN DISCORD SESSION
// ============================================================

    return {

        sdk: discordSdk,

        user: auth.user,

        accessToken: access_token,

        guildId: discordSdk.guildId,

        channelId: discordSdk.channelId

    };

}


// ============================================================
// REUSABLE CONNECTION
// ============================================================

export function connectDiscord() {

    if (!connectionPromise) {

        connectionPromise = initializeDiscord().catch(
            error => {

                connectionPromise = null;

                throw error;

            }
        );

    }

    return connectionPromise;

}
// ============================================================
// RESET DISCORD AUTHORIZATION
// ============================================================

export function resetDiscordConnection() {

    connectionPromise = null;

}
