package com.akufo.tradingbrain

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import org.json.JSONArray

private const val API_URL = "http://127.0.0.1:5000"

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                TradingDashboard()
            }
        }
    }
}

@Composable
@OptIn(ExperimentalMaterial3Api::class)
fun TradingDashboard() {
    var dashboard by remember { mutableStateOf<JSONObject?>(null) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()

    fun refresh() {
        scope.launch {
            loading = true
            error = ""
            try {
                dashboard = withContext(Dispatchers.IO) {
                    val client = OkHttpClient()
                    val request = Request.Builder()
                        .url("$API_URL/api/dashboard")
                        .get()
                        .build()
                    client.newCall(request).execute().use { response ->
                        if (!response.isSuccessful) {
                            throw Exception("HTTP ${response.code}")
                        }
                        JSONObject(response.body?.string() ?: "{}")
                    }
                }
            } catch (e: Exception) {
                error = e.message ?: "Connection failed"
            } finally {
                loading = false
            }
        }
    }

    LaunchedEffect(Unit) {
        refresh()
    }

    val data = dashboard
    val account = data?.optJSONObject("account") ?: JSONObject()
    val system = data?.optJSONObject("system") ?: JSONObject()
    val engine = data?.optJSONObject("engine") ?: JSONObject()
    val settings = data?.optJSONObject("settings") ?: JSONObject()
    val agents = data?.optJSONArray("agents") ?: JSONArray()
    val positions = data?.optJSONArray("open_positions") ?: JSONArray()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("AKUFO TRADING BRAIN") },
                actions = {
                    TextButton(onClick = { refresh() }, enabled = !loading) {
                        Text(if (loading) "Loading..." else "Refresh")
                    }
                }
            )
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text("PAPER TRADING ONLY", style = MaterialTheme.typography.titleMedium)

            if (error.isNotEmpty()) {
                Text(
                    "Connection error: $error\nCheck that the Python dashboard API is running.",
                    color = MaterialTheme.colorScheme.error
                )
            }

            Text("ACCOUNT", style = MaterialTheme.typography.titleLarge)
            InfoCard("Starting capital", "${account.optDouble("initial_capital", 0.0)} USDT")
            InfoCard("Equity", "${account.optDouble("equity", 0.0)} USDT")
            InfoCard("Realized PnL", "${account.optDouble("realized_pnl", 0.0)} USDT")
            InfoCard("Peak equity", "${account.optDouble("peak_equity", 0.0)} USDT")

            Text("ENGINE", style = MaterialTheme.typography.titleLarge)
            InfoCard("Process", if (engine.optBoolean("running")) "RUNNING" else "STOPPED")
            InfoCard("New entries", if (engine.optBoolean("entries_enabled")) "ENABLED" else "DISABLED")
            InfoCard("Mode", system.optString("mode", "UNKNOWN"))
            InfoCard("Exchange", system.optString("exchange", "UNKNOWN"))

            Text("RISK SETTINGS", style = MaterialTheme.typography.titleLarge)
            InfoCard("Open position limit", "${settings.optInt("max_open_positions", 10)}")
            InfoCard("Maximum leverage", "${settings.optInt("leverage", 15)}x")
            InfoCard("Daily loss limit", "${settings.optDouble("max_daily_loss_percent", 25.0)}%")
            InfoCard("Risk per trade", "${settings.optDouble("risk_percent", 3.0)}%")
            InfoCard("Minimum risk/reward", "${settings.optDouble("minimum_risk_reward", 2.0)}")
            InfoCard("Margin mode", settings.optString("margin_mode", "ISOLATED"))
            InfoCard("Minimum confidence", "${settings.optInt("minimum_confidence", 70)}%")

            Text("OPEN POSITIONS (${positions.length()})", style = MaterialTheme.typography.titleLarge)
            if (positions.length() == 0) {
                Text("No open paper positions.")
            } else {
                for (i in 0 until positions.length()) {
                    val position = positions.optJSONObject(i) ?: continue
                    InfoCard(
                        position.optString("symbol", "Unknown"),
                        "${position.optString("side")} | Entry: ${position.optString("entry_price")} | SL: ${position.optString("stop_loss")} | TP: ${position.optString("take_profit")}"
                    )
                }
            }

            Text("AI AGENTS", style = MaterialTheme.typography.titleLarge)
            for (i in 0 until agents.length()) {
                val agent = agents.optJSONObject(i) ?: continue
                InfoCard(
                    agent.optString("name", "Agent"),
                    "${agent.optString("status", "IDLE")} — ${agent.optString("activity", "")}"
                )
            }

            Text(
                "This app currently monitors the paper-trading backend. It does not execute live trades.",
                style = MaterialTheme.typography.bodySmall
            )
        }
    }
}

@Composable
fun InfoCard(title: String, value: String) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text(title, style = MaterialTheme.typography.labelLarge)
            Spacer(modifier = Modifier.height(4.dp))
            Text(value, style = MaterialTheme.typography.bodyLarge)
        }
    }
}
