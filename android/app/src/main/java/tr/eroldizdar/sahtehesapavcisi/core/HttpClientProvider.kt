package tr.eroldizdar.sahtehesapavcisi.core

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.job
import kotlinx.coroutines.withContext
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.util.concurrent.TimeUnit

object HttpClientProvider {
    private val noOpCookieJar = object : CookieJar {
        override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {}
        override fun loadForRequest(url: HttpUrl): List<Cookie> = emptyList()
    }

    val sharedBaseClient: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(6L, TimeUnit.SECONDS)
            .readTimeout(6L, TimeUnit.SECONDS)
            .writeTimeout(6L, TimeUnit.SECONDS)
            .callTimeout(15L, TimeUnit.SECONDS)
            .followRedirects(true)
            .followSslRedirects(true)
            .build()
    }

    fun clientWithTimeout(timeoutSeconds: Long, statelessCookies: Boolean = false): OkHttpClient {
        val safeTimeout = timeoutSeconds.coerceAtLeast(1L)
        val builder = sharedBaseClient.newBuilder()
            .connectTimeout(safeTimeout, TimeUnit.SECONDS)
            .readTimeout(safeTimeout, TimeUnit.SECONDS)
            .writeTimeout(safeTimeout, TimeUnit.SECONDS)
            .callTimeout((safeTimeout * 2L).coerceAtLeast(10L), TimeUnit.SECONDS)
        if (statelessCookies) {
            builder.cookieJar(noOpCookieJar)
        }
        return builder.build()
    }

    suspend fun <T> executeCancellable(
        client: OkHttpClient,
        request: Request,
        handler: (Response) -> T
    ): T = withContext(Dispatchers.IO) {
        val call = client.newCall(request)
        val handle = coroutineContext.job.invokeOnCompletion { cause ->
            if (cause != null) {
                call.cancel()
            }
        }
        try {
            call.execute().use(handler)
        } finally {
            handle.dispose()
        }
    }
}
