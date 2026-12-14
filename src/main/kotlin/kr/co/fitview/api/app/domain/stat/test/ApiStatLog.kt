package kr.co.fitview.api.app.domain.stat.test

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.EnumType
import jakarta.persistence.Enumerated
import jakarta.persistence.GeneratedValue
import jakarta.persistence.GenerationType
import jakarta.persistence.Id
import jakarta.persistence.Table
import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import java.time.LocalDate
import java.time.LocalDateTime

@Entity
@Table(name = "api_stat_log")
class ApiStatLog(
    @Column(name = "stat_date", nullable = false, updatable = false)
    val statDate: LocalDate,

    @Enumerated(EnumType.STRING)
    @Column(name = "method", nullable = false, length = 20, updatable = false)
    val method: ApiStatMethod,

    @Column(name = "path", nullable = false, updatable = false)
    val path: String,

    @Column(name = "created_at", nullable = false, updatable = false)
    val createdAt: LocalDateTime
) {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "api_stat_log_id")
    val id: Long? = null
}
