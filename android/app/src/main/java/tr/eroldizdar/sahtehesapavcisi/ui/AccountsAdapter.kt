package tr.eroldizdar.sahtehesapavcisi.ui

import android.graphics.Color
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.button.MaterialButton
import tr.eroldizdar.sahtehesapavcisi.R
import tr.eroldizdar.sahtehesapavcisi.model.AccountStatus
import tr.eroldizdar.sahtehesapavcisi.model.DetectedAccount
import java.util.Locale

class AccountsAdapter(
    private var items: List<DetectedAccount>,
    private val onOpen: (DetectedAccount) -> Unit,
    private val onReportForm: (DetectedAccount) -> Unit,
    private val onStatusChange: (DetectedAccount, String) -> Unit
) : RecyclerView.Adapter<AccountsAdapter.VH>() {

    class VH(v: View) : RecyclerView.ViewHolder(v) {
        val tvHeader: TextView = v.findViewById(R.id.tvAccHeader)
        val tvStatus: TextView = v.findViewById(R.id.tvAccStatus)
        val tvName: TextView = v.findViewById(R.id.tvAccName)
        val tvUrl: TextView = v.findViewById(R.id.tvAccUrl)
        val tvNote: TextView = v.findViewById(R.id.tvAccNote)
        val btnOpen: MaterialButton = v.findViewById(R.id.btnAccOpen)
        val btnReport: MaterialButton = v.findViewById(R.id.btnAccReport)
        val btnInnocent: MaterialButton = v.findViewById(R.id.btnAccInnocent)
        val btnMine: MaterialButton = v.findViewById(R.id.btnAccMine)
        val btnReported: MaterialButton = v.findViewById(R.id.btnAccReported)
        val btnClosed: MaterialButton = v.findViewById(R.id.btnAccClosed)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH {
        val v = LayoutInflater.from(parent.context).inflate(R.layout.item_account, parent, false)
        return VH(v)
    }

    override fun getItemCount(): Int = items.size

    override fun onBindViewHolder(h: VH, position: Int) {
        val acc = items[position]
        val handleLabel = if (acc.username.lowercase(Locale.ROOT).startsWith("profile.php")) {
            acc.username
        } else {
            "@${acc.username}"
        }
        h.tvHeader.text = "[${acc.platform}] $handleLabel"
        h.tvStatus.text = AccountStatus.displayLabel(acc.status)
        h.tvStatus.setTextColor(
            when (acc.status) {
                AccountStatus.SUSPICIOUS, AccountStatus.NEW -> Color.parseColor("#EF4444")
                AccountStatus.WHITELISTED -> Color.parseColor("#10B981")
                AccountStatus.REPORTED -> Color.parseColor("#F59E0B")
                AccountStatus.TAKEN_DOWN -> Color.parseColor("#94A3B8")
                else -> Color.parseColor("#CBD5E1")
            }
        )
        h.tvName.text = acc.displayName.ifBlank { "(Profil adı yok)" }
        h.tvUrl.text = acc.url
        h.tvNote.text = acc.notes.ifBlank { acc.bio.take(100) }
        h.tvNote.visibility = if (h.tvNote.text.isBlank()) View.GONE else View.VISIBLE

        h.btnOpen.setOnClickListener { onOpen(acc) }
        h.btnReport.setOnClickListener { onReportForm(acc) }
        h.btnInnocent.setOnClickListener { onStatusChange(acc, AccountStatus.IGNORED_INNOCENT) }
        h.btnMine.setOnClickListener { onStatusChange(acc, AccountStatus.WHITELISTED) }
        h.btnReported.setOnClickListener { onStatusChange(acc, AccountStatus.REPORTED) }
        h.btnClosed.setOnClickListener { onStatusChange(acc, AccountStatus.TAKEN_DOWN) }
    }

    fun submitList(newItems: List<DetectedAccount>) {
        items = newItems
        notifyDataSetChanged()
    }
}
