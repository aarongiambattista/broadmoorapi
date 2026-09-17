-- Push Notifications Tables for Broadmoor Weather

-- 1. Push Subscriptions Table
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='PushSubscriptions' and xtype='U')
BEGIN
    CREATE TABLE dbo.PushSubscriptions (
        id INT IDENTITY(1,1) PRIMARY KEY,
        endpoint NVARCHAR(1000) NOT NULL UNIQUE,
        p256dh_key NVARCHAR(255) NOT NULL,
        auth_key NVARCHAR(255) NOT NULL,
        user_agent NVARCHAR(500) NULL,
        rain_alerts_enabled BIT NOT NULL DEFAULT 1,
        lightning_alerts_enabled BIT NOT NULL DEFAULT 1,
        created_at DATETIME2 NOT NULL DEFAULT GETUTCDATE(),
        last_notified_at DATETIME2 NULL
    );

    CREATE INDEX IX_PushSubscriptions_Endpoint ON dbo.PushSubscriptions(endpoint);
END;

-- 2. Alert History & Cooldown Tracking Table
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='AlertHistory' and xtype='U')
BEGIN
    CREATE TABLE dbo.AlertHistory (
        id INT IDENTITY(1,1) PRIMARY KEY,
        alert_type NVARCHAR(50) NOT NULL, -- 'HEAVY_RAIN' or 'THUNDERSTORM'
        value_recorded FLOAT NULL,
        details NVARCHAR(500) NULL,
        triggered_at DATETIME2 NOT NULL DEFAULT GETUTCDATE(),
        subscribers_notified INT NOT NULL DEFAULT 0
    );

    CREATE INDEX IX_AlertHistory_Type_TriggeredAt ON dbo.AlertHistory(alert_type, triggered_at DESC);
END;
