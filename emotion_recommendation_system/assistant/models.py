from django.db import models
from django.contrib.auth.models import User


class AssistantMessage(models.Model):
    ROLE_CHOICES = [
        ('user', 'User'),
        ('assistant', 'Assistant'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assistant_messages')
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    content = models.TextField()
    emotion_context = models.CharField(max_length=24, default='neutral')
    provider = models.CharField(max_length=24, default='local')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'assistant_messages'
        ordering = ['created_at']

    def __str__(self):
        return f"{self.user.username} [{self.role}] ({self.emotion_context})"
