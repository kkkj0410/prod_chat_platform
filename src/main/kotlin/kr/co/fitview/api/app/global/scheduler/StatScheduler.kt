package kr.co.fitview.api.app.global.scheduler

import kr.co.fitview.api.app.domain.stat.service.ActiveMemberStatService
import kr.co.fitview.api.app.domain.stat.service.ApiStatService
import kr.co.fitview.api.app.global.time.Time
import net.javacrumbs.shedlock.spring.annotation.SchedulerLock
import org.springframework.context.annotation.Profile
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Component
import org.springframework.transaction.annotation.Transactional

@Component
@Profile("local", "test")
class StatScheduler(
    private val activeMemberStatService: ActiveMemberStatService,
    private val apiStatService: ApiStatService,
    private val time: Time,
) {

    companion object {
        private const val EVERY_DAY_AT_MIDNIGHT = "0 0 0 * * *"
    }

    @Scheduled(cron = EVERY_DAY_AT_MIDNIGHT)
    @SchedulerLock(
        name = "stat:daily-sync",
        lockAtMostFor = "PT10M",
        lockAtLeastFor = "PT30S"
    )
    @Transactional
    fun syncDailyStatToDatabase() {
        val targetDate = time.nowLocalDate.minusDays(1)
        activeMemberStatService.saveAllFromRedis(targetDate)
        apiStatService.saveAllFromRedis(targetDate)
    }

}
