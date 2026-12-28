package kr.co.fitview.api.app.global.scheduler

import kr.co.fitview.api.app.domain.chat.dto.ExpireWorkoutRequest
import kr.co.fitview.api.app.domain.chat.service.ChatNoticeMessageService
import kr.co.fitview.api.app.domain.workout.dto.response.WorkoutRequestUpdateResponse
import kr.co.fitview.api.app.domain.workout.service.WorkoutRequestService
import net.javacrumbs.shedlock.spring.annotation.SchedulerLock
import org.springframework.context.annotation.Profile
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Component
import org.springframework.transaction.annotation.Transactional

@Component
@Profile("local", "test")
class WorkoutRequestExpireScheduler(
    private val workoutRequestService : WorkoutRequestService,
    private val chatNoticeMessageService: ChatNoticeMessageService,
) {

    @Scheduled(fixedRate = 60_000)
    @Transactional
    @SchedulerLock(
        name = "workout:request:expire-modification",
        lockAtMostFor = "PT50S",
        lockAtLeastFor = "PT10S"
    )
    fun modifyAllExpireWorkoutRequest() {
        val response = workoutRequestService.modifyAllWorkoutRequestExpire()

        saveAllExpireNoticeMessage(response)
    }

    private fun saveAllExpireNoticeMessage(response: List<WorkoutRequestUpdateResponse>) {
        val expireWorkoutRequest = response.map {
            ExpireWorkoutRequest(
                memberOneId = it.fromMemberId,
                memberTwoId = it.toMemberId,
                chatRoomId = it.chatRoomId
            )
        }

        chatNoticeMessageService.addAllExpireChatNoticeFrom(expireWorkoutRequest)
    }
}