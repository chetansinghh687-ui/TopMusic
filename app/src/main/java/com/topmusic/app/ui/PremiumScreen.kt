package com.topmusic.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.topmusic.app.vm.MainViewModel

@Composable
fun PremiumScreen(vm: MainViewModel) {
    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Text("TopMusic Premium", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Text(
                "Current Plan: ${vm.session.plan.uppercase()}",
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.SemiBold,
            )
            vm.statusBanner?.let {
                Spacer(Modifier.height(6.dp))
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
            }
        }

        item {
            PlanCard(
                title = "Premium Monthly",
                price = "₹119 / month",
                bullets = listOf(
                    "Ad-free music listening",
                    "Very High & Lossless audio quality",
                    "Unlimited licensed offline downloads",
                    "5-band Equalizer, Bass Boost & Connect handoff",
                ),
                active = vm.session.plan == "premium_monthly",
                onSelect = { vm.subscribePlan("premium_monthly") },
            )
        }

        item {
            PlanCard(
                title = "Premium Annual (Save 17%)",
                price = "₹1,189 / year",
                bullets = listOf(
                    "All Premium Monthly features",
                    "AI DJ & Discover Weekly priority",
                    "Yearly wrapped listening insights",
                ),
                active = vm.session.plan == "premium_annual",
                onSelect = { vm.subscribePlan("premium_annual") },
            )
        }

        item {
            PlanCard(
                title = "Family Plan (Up to 6 Accounts)",
                price = "₹179 / month",
                bullets = listOf(
                    "6 individual Premium profiles",
                    "Explicit content & parental controls",
                    "Shared Family Mix playlist",
                ),
                active = vm.session.plan == "family",
                onSelect = { vm.subscribePlan("family") },
            )
        }

        if (vm.session.isPremium) {
            item {
                OutlinedButton(onClick = vm::cancelPremium, modifier = Modifier.fillMaxWidth()) {
                    Text("Cancel Subscription & Revert to Free")
                }
            }
        }
    }
}

@Composable
private fun PlanCard(
    title: String,
    price: String,
    bullets: List<String>,
    active: Boolean,
    onSelect: () -> Unit,
) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            Text(price, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary)
            bullets.forEach { b ->
                Text("• $b", style = MaterialTheme.typography.bodySmall)
            }
            Spacer(Modifier.height(6.dp))
            Button(onClick = onSelect, enabled = !active, modifier = Modifier.fillMaxWidth()) {
                Text(if (active) "Current Active Plan" else "Choose $title")
            }
        }
    }
}
