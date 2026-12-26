package tr.eroldizdar.sahtehesapavcisi.worker

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import tr.eroldizdar.sahtehesapavcisi.core.AccountStore
import tr.eroldizdar.sahtehesapavcisi.core.NameMatcher
import tr.eroldizdar.sahtehesapavcisi.core.NotificationHelper
import tr.eroldizdar.sahtehesapavcisi.core.OsintSearcher
import tr.eroldizdar.sahtehesapavcisi.core.PlatformChecker
import tr.eroldizdar.sahtehesapavcisi.core.UsernameGenerator
import tr.eroldizdar.sahtehesapavcisi.model.AccountStatus
import tr.eroldizdar.sahtehesapavcisi.model.DetectedAccount
import java.io.IOException
import java.util.concurrent.TimeUnit

class EveningScanWorker(
    appContext: Context,
    params: WorkerParameters
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result = coroutineScope {
        try {
            val store = AccountStore.getInstance(applicationContext.filesDir)
            val cfg = store.config
            val hasAnyPlatform = cfg.enableInstagram || cfg.enableFacebook || cfg.enableTikTok
            val hasTargets = (hasAnyPlatform && (cfg.baseHandles.isNotEmpty() || cfg.fullNames.isNotEmpty())) ||
                cfg.googleAlertsRssUrls.isNotEmpty()
            if (!hasTargets) {
                return@coroutineScope Result.success()
            }

            val checker = PlatformChecker()
            val matcher = NameMatcher(cfg.fullNames, cfg.baseHandles, cfg.contextKeywords)
            val osint = OsintSearcher()
            val scanId = withContext(Dispatchers.IO) { store.startScan() }
            val sem = Semaphore(6)
            val newlyFound = mutableListOf<DetectedAccount>()

            // 1. Kapanan hesapları yeniden kontrol et (userMarked kilitli hesaplara asla dokunma)
            val activeToCheck = store.getAll().filter {
                !it.userMarked && it.status in setOf(AccountStatus.NEW, AccountStatus.SUSPICIOUS, AccountStatus.REPORTED)
            }
            activeToCheck.map { acc ->
                async(Dispatchers.IO) {
                    sem.withPermit {
                        if (isStopped) return@withPermit
                        val res = checker.checkByPlatform(acc.platform, acc.username, acc.url)
                        if (res != null && !res.exists && res.confirmedMissing) {
                            store.updateStatus(
                                acc.key,
                                AccountStatus.TAKEN_DOWN,
                                "Hesap kapatılmış (otomatik)",
                                userMarked = false
                            )
                        }
                    }
                }
            }.awaitAll()

            if (isStopped) return@coroutineScope Result.success()

            // 2. Google Alerts RSS + DuckDuckGo OSINT
            val hits = osint.fetchGoogleAlertsRss(cfg.googleAlertsRssUrls) +
                if (hasAnyPlatform && cfg.fullNames.isNotEmpty()) {
                    osint.searchDuckDuckGo(cfg.fullNames, cfg.enableInstagram, cfg.enableFacebook, cfg.enableTikTok)
                } else {
                    emptyList()
                }
            for (h in hits) {
                if (isStopped) break
                val (isNew, acc) = store.addOrUpdate(
                    h.platform, h.username, h.url, h.displayName, h.bio, h.source, scanId
                )
                if (isNew && !acc.userMarked) {
                    val (st, reason) = matcher.evaluate(acc.username, acc.displayName, acc.bio)
                    val finalNote = if (acc.notes.isNotBlank()) "${acc.notes} | $reason" else reason
                    store.updateStatus(acc.key, st, finalNote)
                    if (st != AccountStatus.IGNORED_INNOCENT) {
                        synchronized(newlyFound) { newlyFound.add(acc.copy(status = st, notes = finalNote)) }
                    }
                }
            }

            if (isStopped) {
                if (newlyFound.isNotEmpty()) {
                    NotificationHelper.notifyNewAccounts(applicationContext, newlyFound)
                }
                return@coroutineScope Result.success()
            }

            // 3. Varyasyon taraması (arka plan için hızlı öncelikli alt küme)
            if (hasAnyPlatform) {
                val variations = UsernameGenerator.generate(
                    cfg.baseHandles,
                    cfg.fullNames,
                    cfg.contextKeywords,
                    depth = "quick"
                )
                for (batch in variations.chunked(25)) {
                    if (isStopped) break
                    batch.map { candidate ->
                        async(Dispatchers.IO) {
                            sem.withPermit {
                                if (isStopped) return@withPermit
                                val checks = buildList {
                                    if (cfg.enableInstagram) add(checker.checkInstagram(candidate))
                                    if (cfg.enableFacebook) add(checker.checkFacebook(candidate))
                                    if (cfg.enableTikTok) add(checker.checkTikTok(candidate))
                                }
                                for (res in checks.filter { it.exists }) {
                                    val (isNew, acc) = store.addOrUpdate(
                                        res.platform, res.username, res.url, res.displayName, res.bio, "direct_scan", scanId
                                    )
                                    if (isNew && !acc.userMarked) {
                                        val (st, reason) = matcher.evaluate(acc.username, acc.displayName, acc.bio)
                                        val finalNote = if (acc.notes.isNotBlank()) "${acc.notes} | $reason" else reason
                                        store.updateStatus(acc.key, st, finalNote)
                                        if (st != AccountStatus.IGNORED_INNOCENT) {
                                            synchronized(newlyFound) {
                                                newlyFound.add(acc.copy(status = st, notes = finalNote))
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }.awaitAll()
                }
            }

            if (newlyFound.isNotEmpty()) {
                NotificationHelper.notifyNewAccounts(applicationContext, newlyFound)
            }
            Result.success()
        } catch (e: CancellationException) {
            throw e
        } catch (_: IOException) {
            if (runAttemptCount < 3) Result.retry() else Result.failure()
        } catch (_: Exception) {
            if (runAttemptCount < 2) Result.retry() else Result.failure()
        }
    }

    companion object {
        private const val WORK_NAME = "SahteHesapAvcisi_PeriodicScan"

        fun schedule(context: Context, enabled: Boolean) {
            val wm = WorkManager.getInstance(context.applicationContext)
            if (!enabled) {
                wm.cancelUniqueWork(WORK_NAME)
                return
            }
            val constraints = Constraints.Builder()
                .setRequiredNetworkType(NetworkType.CONNECTED)
                .setRequiresBatteryNotLow(true)
                .build()
            val req = PeriodicWorkRequestBuilder<EveningScanWorker>(2, TimeUnit.HOURS)
                .setConstraints(constraints)
                .build()
            wm.enqueueUniquePeriodicWork(WORK_NAME, ExistingPeriodicWorkPolicy.UPDATE, req)
        }
    }
}
