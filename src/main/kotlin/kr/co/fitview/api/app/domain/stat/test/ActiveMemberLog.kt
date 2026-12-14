package kr.co.fitview.api.app.domain.stat.test
import jakarta.persistence.*
import java.time.LocalDate
import java.time.LocalDateTime

@Entity
@Table(name = "active_member_log")
class ActiveMemberLog(
    @Column(name = "stat_date", nullable = false, updatable = false)
    val statDate: LocalDate,

    @Column(name = "member_id", nullable = false, updatable = false)
    val memberId: Long,

    @Column(name = "created_at", nullable = false, updatable = false)
    val createdAt: LocalDateTime
) {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "active_member_log_id")
    val id: Long? = null
}
