package com.example.preview

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.*
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.window.ComposeViewport
import kotlinx.browser.document
import com.example.remotecompose.shared.LayoutConfig
import kotlinx.coroutines.flow.collect
import kotlinx.serialization.json.Json

private val json = Json { ignoreUnknownKeys = true }

external interface MessageEventData : JsAny {
    val data: JsString?
}

@JsFun("(event) => { const d = event.data; return (typeof d === 'string') ? d : (typeof d === 'object' ? JSON.stringify(d) : ''); }")
external fun getMessageData(event: JsAny): String

var globalConfig: LayoutConfig = LayoutConfig()
var configVersion: Int = 0

@JsFun("(callback) => { window.addEventListener('message', (e) => { callback(e); }); }")
external fun addMessageListener(callback: (JsAny) -> Unit)

// Posts element bounds up to the editor (parent frame) for the hover-highlight overlay.
@JsFun("(json) => { try { window.parent.postMessage(json, '*'); } catch (e) {} }")
external fun postBoundsToParent(json: String)

@OptIn(ExperimentalComposeUiApi::class)
fun main() {
    val body = document.body ?: return

    addMessageListener { event ->
        try {
            val str = getMessageData(event)
            if (str.startsWith("{")) {
                globalConfig = json.decodeFromString<LayoutConfig>(str)
                configVersion++
            }
        } catch (_: Exception) {}
    }

    ComposeViewport(body) {
        var config by remember { mutableStateOf(globalConfig) }
        var version by remember { mutableIntStateOf(configVersion) }

        LaunchedEffect(Unit) {
            kotlinx.coroutines.delay(100)
            while (true) {
                if (configVersion != version) {
                    config = globalConfig
                    version = configVersion
                }
                kotlinx.coroutines.delay(50)
            }
        }

        // Stream element bounds to the editor whenever layout changes (resize, scroll, edits).
        LaunchedEffect(Unit) {
            snapshotFlow {
                val sig = StringBuilder()
                sig.append(BoundsReporter.rootW).append('x').append(BoundsReporter.rootH).append('|')
                for ((k, v) in BoundsReporter.nodes) {
                    sig.append(k).append(':').append(v[0]).append(',').append(v[1])
                        .append(',').append(v[2]).append(',').append(v[3]).append(';')
                }
                sig.toString()
            }.collect {
                if (BoundsReporter.rootW > 0f) {
                    val sb = StringBuilder()
                    sb.append("{\"__rcBounds\":true,\"rootW\":").append(BoundsReporter.rootW)
                        .append(",\"rootH\":").append(BoundsReporter.rootH).append(",\"nodes\":{")
                    var first = true
                    for ((k, v) in BoundsReporter.nodes) {
                        if (!first) sb.append(',')
                        first = false
                        sb.append('"').append(k).append("\":[")
                            .append(v[0]).append(',').append(v[1]).append(',')
                            .append(v[2]).append(',').append(v[3]).append(']')
                    }
                    sb.append("}}")
                    postBoundsToParent(sb.toString())
                }
            }
        }

        Box(modifier = Modifier.fillMaxSize().background(Color.White)) {
            PreviewRenderer(config)
        }
    }
}
